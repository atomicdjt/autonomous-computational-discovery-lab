"""One durable execution service shared by scientist CLI, API and UI."""
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import psutil

from acdl.core.bundle import ReproducibilityBundle
from acdl.core.evidence import ScientificPropertyRecord, ValidationCheckResult, validate_calculation_claims
from acdl.core.execution_plan import ActionType, ExecutionPlan, ExecutionStagePlan
from acdl.core.provenance import PROVActivityType, PROVEntityType, ProvenanceGraph, get_environment_fingerprint
from acdl.core.serialization import atomic_write, canonical_json, digest_json, read_json, safe_relative_path
from acdl.core.storage import Ledger, TERMINAL, utc_now
from acdl.domain import JobRequest, METHOD_CATALOG, MethodKind


PACKAGE_ROOT = Path(__file__).resolve().parent


def code_identity() -> dict:
    sources = {p.relative_to(PACKAGE_ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(PACKAGE_ROOT.rglob("*.py"))}
    versions = {}
    for package in ("numpy", "scipy", "ase", "rdkit", "openmm", "pydantic", "matplotlib"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not_installed"
    return {"acdl_source_sha256": digest_json(sources), "source_files": sources, "python": sys.version,
        "libraries": versions, "os": sys.platform}


def validated_parameters(kind: MethodKind, parameters: dict) -> dict:
    if kind in {MethodKind.MATERIALS, MethodKind.ADAPTIVE_EOS}:
        from acdl.engines.materials_ase import MaterialsEOSInput
        model = MaterialsEOSInput
    elif kind == MethodKind.MOLECULAR:
        from acdl.engines.molecular_rdkit import MolecularInput
        model = MolecularInput
    elif kind == MethodKind.OPENMM_MINIMIZE:
        from acdl.engines.molecular_openmm import OpenMMInput
        model = OpenMMInput
    else:
        from acdl.engines.openmm_md import MDInput
        model = MDInput
    extra = set(parameters) - set(model.model_fields)
    if extra:
        raise ValueError(f"Unsupported method parameters: {sorted(extra)}")
    return model.model_validate(parameters).model_dump(mode="json")


def _checked_result(result: dict, kind: MethodKind) -> tuple[list[ScientificPropertyRecord], bool]:
    properties = [ScientificPropertyRecord.model_validate(p) for p in result.get("property_records", [])]
    checks = [ValidationCheckResult.model_validate(c, strict=True) for c in result.get("checks", [])]
    completed = bool(checks) and all(check.passed for check in checks)
    validate_calculation_claims(properties, checks, method_kind=kind.value, completed=completed)
    return properties, completed


class ExecutionService:
    def __init__(self, workspace: Path):
        self.workspace = Path(workspace).resolve()
        self.data_dir = self.workspace / ".acdl"
        self.ledger = Ledger(self.data_dir / "ledger.sqlite3")
        self.ledger.recover()

    def submit(self, request: JobRequest, *, rerun: bool = False) -> dict:
        # The public local policy supports only bounded free local methods.
        limits = request.limits
        if limits.max_cpu_cores > 2 or limits.max_walltime_seconds > 600 or limits.max_memory_mb > 4096 or limits.max_disk_mb > 256 or limits.authorized_external_spend_usd != 0:
            raise ValueError("Local policy: <=2 CPU threads, <=600 seconds, <=4096 MB RAM, <=256 MB artifacts, zero external spend")
        parameters = validated_parameters(request.kind, request.parameters)
        request = request.model_copy(update={"parameters": parameters})
        if len(request.model_dump_json().encode("utf-8")) > 4 * 1024 * 1024:
            raise ValueError("Execution request exceeds 4 MiB")
        identity = {"request": request.model_dump(mode="json"), "environment": code_identity()}
        return self.ledger.submit(request, identity, rerun=rerun)

    def plan(self, request: JobRequest, job_id: str) -> ExecutionPlan:
        method = METHOD_CATALOG[request.kind.value]
        return ExecutionPlan(plan_id=f"plan_{job_id}", campaign_id=request.campaign_id,
            purpose=method["outputs"], question=request.question or method["scope"], scientific_rationale=method["scope"],
            resource_limits=request.limits, created_at_utc=utc_now(), stages=[
                ExecutionStagePlan(stage_id="compute", name=method["outputs"], action_type=ActionType.LOCAL_COMPUTE,
                    engine_or_tool=method["engine"], parameters=request.parameters, expected_outputs=["result.json", "diagnostics", "structures where applicable"],
                    stop_conditions=["timeout", "memory/disk cap", "invalid input", "user cancellation"]),
                ExecutionStagePlan(stage_id="export", name="Check and publish immutable evidence", action_type=ActionType.LOCAL_DATA_READ,
                    engine_or_tool="acdl_evidence", expected_outputs=["verified bundle", "persisted outcome"]),
            ])

    def run(self, job_id: str) -> dict:
        job = self.ledger.get(job_id)
        if job["state"] in TERMINAL:
            return job
        owner = uuid.uuid4().hex
        pid, parent_started = os.getpid(), psutil.Process().create_time()
        if not self.ledger.claim(job_id, owner, pid, parent_started):
            return self.ledger.get(job_id)
        request = JobRequest.model_validate(job["request"])
        if job["identity"]["environment"] != code_identity():
            self.ledger.transition(job_id, "blocked", owner=owner, reason="Source/dependency environment changed after planning; submit a new revision", error={"classification": "ENVIRONMENT_CHANGED", "message": "Execution identity changed; old job will not silently use new code"})
            return self.ledger.get(job_id)
        job_dir = self.data_dir / "runs" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        plan_path = job_dir / "plan.json"
        if not plan_path.exists():
            atomic_write(plan_path, self.plan(request, job_id).model_dump_json(indent=2))
        try:
            finished = self._completed_compute(job_dir, job_id, request)
            if finished:
                directory, envelope = finished
                self.ledger.event(job_id, "compute_reused", {"directory": str(directory), "reason": "Verified complete atomic stage; computation not repeated"})
            else:
                attempt = self.ledger.start_attempt(job_id, owner, "compute")
                directory = job_dir / f"compute_{attempt}"
                directory.mkdir(exist_ok=False)
                atomic_write(directory / "request.json", request.model_dump_json())
                stop = self._process(job_id, owner, request, directory, pid, parent_started)
                if stop:
                    target, error = stop
                    self.ledger.end_attempt(attempt, target, error)
                    self.ledger.transition(job_id, target, owner=owner, reason=error["message"], error=error)
                    return self.ledger.get(job_id)
                self.ledger.end_attempt(attempt, "completed", {"directory": str(directory)})
                envelope = self._verify_compute(directory, job_id, request)
            self.ledger.transition(job_id, "checking", owner=owner, reason="Checking complete stage artifacts and scientific records")
            self._publish(job_id, owner, request, directory, envelope, plan_path)
        except Exception as exc:
            current = self.ledger.get(job_id)
            if current["state"] not in TERMINAL:
                target = "cancelled" if current["control"] == "cancel" else "paused" if current["control"] == "pause" else "failed"
                self.ledger.transition(job_id, target, owner=owner, reason=str(exc), error={"classification": "USER_CONTROL" if current["control"] else "INFRASTRUCTURE_OR_INTEGRITY_FAILURE", "type": type(exc).__name__, "message": str(exc)})
        return self.ledger.get(job_id)

    def _process(self, job_id, owner, request, directory, parent_pid, parent_started):
        environment = os.environ.copy()
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OPENMM_CPU_THREADS"):
            environment[name] = str(request.limits.max_cpu_cores)
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONPATH"] = str(PACKAGE_ROOT.parent)
        args = [sys.executable, "-m", "acdl.worker", "--request", str(directory / "request.json"), "--directory", str(directory),
            "--job-id", job_id, "--parent-pid", str(parent_pid), "--parent-started", str(parent_started)]
        start = time.monotonic()
        peak_memory, last_heartbeat = 0, 0
        with (directory / "worker.log").open("wb") as log:
            process = subprocess.Popen(args, cwd=self.workspace, env=environment, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            self.ledger.event(job_id, "worker_spawned", {"pid": process.pid, "command": args, "thread_limits": request.limits.max_cpu_cores})
            reason, target = None, None
            try:
                while process.poll() is None:
                    current = self.ledger.get(job_id)
                    elapsed = time.monotonic() - start
                    try:
                        memory = psutil.Process(process.pid).memory_info().rss
                    except psutil.Error:
                        memory = 0
                    peak_memory = max(memory, peak_memory)
                    disk = sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())
                    if current["control"]:
                        target = "cancelled" if current["control"] == "cancel" else "paused"
                        reason = "User requested " + current["control"]
                    elif elapsed > request.limits.max_walltime_seconds:
                        target, reason = "failed", "Wall-time budget exceeded"
                    elif memory > request.limits.max_memory_mb * 1024 * 1024:
                        target, reason = "failed", "Memory budget exceeded"
                    elif disk > request.limits.max_disk_mb * 1024 * 1024:
                        target, reason = "failed", "Artifact disk budget exceeded"
                    if reason:
                        process.terminate()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)
                        break
                    if elapsed - last_heartbeat > 3:
                        if not self.ledger.heartbeat(job_id, owner):
                            raise RuntimeError("Worker lease lost")
                        last_heartbeat = elapsed
                    time.sleep(0.1)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
            usage = {"wall_seconds": time.monotonic() - start, "peak_observed_rss_mb": peak_memory / 1024 ** 2,
                "return_code": process.returncode, "resource_enforcement": "Thread environment caps and sampled RSS/disk/wall-time monitor; not an OS sandbox"}
            atomic_write(directory / "resource_usage.json", canonical_json(usage))
            self.ledger.event(job_id, "worker_finished", usage)
            if reason:
                return target, {"classification": "USER_CONTROL" if target in {"paused", "cancelled"} else "RESOURCE_LIMIT", "message": reason}
            if process.returncode:
                error = read_json(directory / "error.json") if (directory / "error.json").exists() else {"type": "WorkerExit", "message": f"Worker exited {process.returncode}; inspect worker.log"}
                return ("blocked" if process.returncode == 2 else "failed"), {"classification": "INPUT_OR_PARAMETERIZATION" if process.returncode == 2 else "EXECUTION_FAILURE", **error}
        return None

    @staticmethod
    def _verify_compute(directory: Path, job_id: str, request: JobRequest):
        envelope = read_json(directory / "compute_complete.json")
        if envelope["job_id"] != job_id or envelope["request_sha256"] != digest_json(request.model_dump(mode="json")):
            raise ValueError("Completed stage identity mismatch")
        for artifact in envelope["files"]:
            relative = safe_relative_path(artifact["path"])
            path = directory / relative
            if path.is_symlink() or not path.is_file() or path.stat().st_size != artifact["size_bytes"] or hashlib.sha256(path.read_bytes()).hexdigest() != artifact["sha256"]:
                raise ValueError(f"Completed-stage artifact integrity failed: {relative}")
        if hashlib.sha256((directory / "result.json").read_bytes()).hexdigest() != envelope["result_sha256"]:
            raise ValueError("Result hash mismatch")
        return envelope

    def _completed_compute(self, job_dir, job_id, request):
        for directory in sorted(job_dir.glob("compute_*"), reverse=True):
            if (directory / "compute_complete.json").is_file():
                return directory, self._verify_compute(directory, job_id, request)
        return None

    def _publish(self, job_id, owner, request, directory, envelope, plan_path):
        planned_environment = self.ledger.get(job_id)["identity"]["environment"]
        if planned_environment != code_identity():
            raise ValueError("Code or scientific dependency changed during computation; preserve partial outputs and submit a new revision")
        result = read_json(directory / "result.json")
        properties, completed = _checked_result(result, request.kind)
        checks = result.get("checks", [])
        state = "completed" if completed else "inconclusive"
        if request.kind == MethodKind.ADAPTIVE_EOS:
            for iteration in result["iterations"]:
                _checked_result(iteration["result"], request.kind)
            _checked_result(result["final_result"], request.kind)
        export_attempt = self.ledger.start_attempt(job_id, owner, "export")
        environment_path = directory / "environment.json"
        if not environment_path.exists():
            atomic_write(environment_path, canonical_json(get_environment_fingerprint()))
        prov = ProvenanceGraph(graph_id=f"graph_{job_id}", campaign_id=request.campaign_id, run_id=job_id, environment=read_json(environment_path))
        engine = METHOD_CATALOG[request.kind.value]["engine"]
        version = self.ledger.get(job_id)["identity"]["environment"]["libraries"].get({"ase_emt": "ase", "rdkit_mmff94": "rdkit"}.get(engine, "openmm"))
        prov.add_agent("agent_engine", engine, version=version)
        input_entity = prov.add_entity("input_request", PROVEntityType.INPUT_DECK, "Canonical validated execution request", sha256=digest_json(request.model_dump(mode="json")), value=request.model_dump(mode="json"))
        activity_id = properties[0].provenance_id if properties else f"activity_{job_id}"
        prov.add_activity(activity_id, PROVActivityType.MD_SIMULATION if request.kind == MethodKind.OPENMM_MD else PROVActivityType.ENERGY_CALCULATION,
            engine, started_at_utc=envelope["started_utc"], ended_at_utc=envelope["ended_utc"], used_entities=[input_entity.id], associated_agent_id="agent_engine", parameters=request.parameters)
        for p in properties:
            if p.provenance_id not in prov.activities:
                prov.add_activity(p.provenance_id, PROVActivityType.PROPERTY_EXTRACTION, p.method,
                    started_at_utc=envelope["started_utc"], ended_at_utc=envelope["ended_utc"], used_entities=[input_entity.id], associated_agent_id="agent_engine")
            prov.add_entity(p.property_id, PROVEntityType.COMPUTED_PROPERTY, p.name, value=p.model_dump(mode="json"), generated_by_activity_id=p.provenance_id, derived_from_entity_ids=[input_entity.id])
        for index, source in enumerate(request.source_records):
            source_id = f"source_{index}"
            prov.add_entity(source_id, PROVEntityType.BENCHMARK_DATASET, "Imported source snapshot", sha256=digest_json(source), value=source)
            prov.activities[activity_id].used_entities.append(source_id)
        for artifact in envelope["files"]:
            prov.add_entity(f"artifact_{digest_json(artifact)[:16]}", PROVEntityType.SIMULATION_OUTPUT, artifact["path"],
                path=f"artifacts/{artifact['path']}", sha256=artifact["sha256"], generated_by_activity_id=activity_id, derived_from_entity_ids=[input_entity.id])
        # Export attempts have unique paths, including after a crash during packaging.
        bundle = ReproducibilityBundle(request.campaign_id, f"{job_id}_export{export_attempt}", self.workspace)
        bundle.add_file(plan_path, "plan.json", "plan", "application/json")
        bundle.add_content(request.model_dump_json(indent=2), "replay_request.json", "input", "application/json")
        bundle.add_content(canonical_json(self.ledger.get(job_id)["identity"]), "identity.json", "environment", "application/json")
        for source in sorted(PACKAGE_ROOT.rglob("*.py")):
            bundle.add_file(source, f"code/acdl/{source.relative_to(PACKAGE_ROOT).as_posix()}", "implementation_source_snapshot", "text/x-python")
        engine_result = result.get("final_result", result)
        if engine_result.get("input_deck_verbatim"):
            bundle.add_content(engine_result["input_deck_verbatim"], "decks/typed_method_replay.py", "procedural_replay_deck", "text/x-python")
        for file in sorted(directory.iterdir()):
            if file.is_file():
                bundle.add_file(file, f"artifacts/{file.name}", "results" if file.name == "result.json" else "artifact")
        bundle.add_content(canonical_json(self.ledger.events(job_id)), "events.json", "log", "application/json")
        bundle.add_content(canonical_json(self.ledger.attempts(job_id)), "attempts.json", "log", "application/json")
        bundle.add_content(
            "# Procedural replay\n\nVerify the ZIP before manual extraction. With the same dependency lock, run:\n\n"
            "python -m acdl.cli jobs replay --request <extracted>/replay_request.json --workspace <new-workspace>\n\n"
            "Only allowlisted typed methods run. Imported scripts in an archive are never executed.\n"
            "Numerical equality across hardware/platforms is not promised. A checkpoint requires compatible OpenMM/platform/hardware.\n",
            "REPLAY.md", "replay_guide")
        archive = bundle.finalize(prov, replay_command="REM See REPLAY.md for the typed procedural replay command.")
        valid, audit = ReproducibilityBundle.verify_bundle_archive(archive)
        if not valid:
            raise ValueError(f"Generated evidence bundle failed verification: {audit}")
        outcome = {"schema_version": "acdl.outcome/1", "job_id": job_id, "campaign_id": request.campaign_id,
            "state": state, "kind": request.kind.value, "question": request.question,
            "result": result, "properties": [p.model_dump(mode="json") for p in properties],
            "checks": checks, "bundle_path": str(archive), "bundle_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "provenance": prov.to_w3c_prov_dict(), "resource_usage": read_json(directory / "resource_usage.json") if (directory / "resource_usage.json").exists() else {"status": "Interrupted parent; sampling record unavailable"},
            "compute_directory": str(directory), "created_utc": utc_now(),
            "diagnostic_next_actions": diagnostic_actions(result, request.kind.value)}
        self.ledger.end_attempt(export_attempt, "completed", {"archive": str(archive), "verified_files": audit["files_checked"]})
        if planned_environment != code_identity():
            raise ValueError("Code or scientific dependency changed during export; archive retained without an accepted outcome")
        self.ledger.complete(job_id, owner, outcome, [{"path": str(archive), "sha256": outcome["bundle_sha256"], "role": "evidence_bundle"}])

    def resume(self, job_id: str) -> dict:
        self.ledger.recover()
        if self.ledger.get(job_id)["state"] == "paused":
            self.ledger.transition(job_id, "queued", reason="User resume: restart incomplete computation or reuse verified completed stage")
        return self.run(job_id)


def diagnostic_actions(result: dict, kind: str) -> list[dict]:
    actions = []
    for check in result.get("checks", []):
        if not check["passed"]:
            actions.append({"priority": 1, "diagnostic": check["check_name"], "action": check["message"], "cost": "Review before further compute"})
    if kind in {"materials_eos", "adaptive_eos"}:
        actions.append({"priority": 2, "diagnostic": "model_discrepancy_unquantified", "action": "Compare same-phase/condition reference data and EOS grid sensitivity before any physical accuracy claim", "cost": "Low local compute; reference review"})
    elif kind == "molecular_conformers":
        actions.append({"priority": 2, "diagnostic": "ensemble_coverage", "action": "Run a separate seed/ensemble size study; inspect charge, fragments and unresolved stereochemistry", "cost": "Bounded local conformers"})
    elif kind == "openmm_md":
        actions.append({"priority": 1, "diagnostic": "sampling_not_established", "action": "Inspect stability, then plan longer independent replicas and equilibration analysis before equilibrium interpretation", "cost": "Requires explicit larger scientific protocol/budget"})
    return actions
