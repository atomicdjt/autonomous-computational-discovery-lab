"""Run bounded, real local scientific acceptance jobs into a fresh workspace.

This does not silently interpret model calculations as experimental validation.
Each method is executed through the same durable service used by CLI and UI.
"""
import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

from acdl.core.bundle import ReproducibilityBundle
from acdl.core.serialization import atomic_write, canonical_json
from acdl.domain import JobRequest, MethodKind
from acdl.service import ExecutionService


def run_case(service, label, kind, parameters):
    request = JobRequest(campaign_id=label, kind=kind, question=f"What numerical result and diagnostics follow from the declared {label} model and inputs?", parameters=parameters)
    started = time.monotonic()
    job = service.run(service.submit(request)["id"])
    seconds = time.monotonic() - started
    outcome = job.get("outcome") or {}
    archive = outcome.get("bundle_path")
    valid, audit = ReproducibilityBundle.verify_bundle_archive(Path(archive)) if archive else (False, {})
    return {"label": label, "job_id": job["id"], "kind": kind.value, "state": job["state"], "seconds": seconds,
        "checks": outcome.get("checks", []), "properties": [{"name": p["name"], "value": p["value"], "units": p["units"], "evidence_state": p["evidence_state"]} for p in outcome.get("properties", [])],
        "bundle_path": archive, "bundle_valid": valid, "bundle_audit": audit, "error": job.get("error"),
        "resource_usage": outcome.get("resource_usage"), "result_diagnostics": outcome.get("result", {}).get("fit_diagnostics") or outcome.get("result", {}).get("diagnostics")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=Path("demonstrations") / ("acceptance_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")))
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=False)
    service = ExecutionService(workspace)
    cases = []
    guesses = {"Al": 4.05, "Cu": 3.60, "Ag": 4.09, "Au": 4.08, "Ni": 3.52, "Pd": 3.89, "Pt": 3.92}
    for element, guess in guesses.items():
        cases.append(run_case(service, f"emt_{element.lower()}", MethodKind.MATERIALS,
            {"element": element, "lattice_constant_guess": guess, "strain_range": 0.08, "num_points": 9}))
    cases.append(run_case(service, "emt_cu_adaptive", MethodKind.ADAPTIVE_EOS,
        {"element": "Cu", "lattice_constant_guess": 3.60, "strain_range": 0.08, "num_points": 9}))
    cases.append(run_case(service, "aspirin_seed42", MethodKind.MOLECULAR,
        {"smiles": "CC(=O)Oc1ccccc1C(=O)O", "name": "Aspirin", "num_conformers": 10, "random_seed": 42}))
    cases.append(run_case(service, "aspirin_seed43", MethodKind.MOLECULAR,
        {"smiles": "CC(=O)Oc1ccccc1C(=O)O", "name": "Aspirin", "num_conformers": 10, "random_seed": 43}))
    cases.append(run_case(service, "charged_ammonium", MethodKind.MOLECULAR,
        {"smiles": "[NH4+]", "name": "Ammonium", "num_conformers": 3}))
    cases.append(run_case(service, "unassigned_stereocenter", MethodKind.MOLECULAR,
        {"smiles": "CC(O)C(=O)O", "name": "Lactic acid unspecified stereo", "num_conformers": 5}))
    cases.append(run_case(service, "metal_ion", MethodKind.MOLECULAR,
        {"smiles": "[Na+]", "name": "Sodium ion", "num_conformers": 2}))
    cases.append(run_case(service, "invalid_ring", MethodKind.MOLECULAR,
        {"smiles": "C1CC", "name": "Invalid ring", "num_conformers": 2}))
    cases.append(run_case(service, "alanine_minimize", MethodKind.OPENMM_MINIMIZE,
        {"platform_name": "Reference", "max_minimization_steps": 1000}))
    cases.append(run_case(service, "alanine_md_vacuum", MethodKind.OPENMM_MD,
        {"platform_name": "Reference", "equilibration_steps": 100, "production_steps": 100, "report_interval": 20}))
    cases.append(run_case(service, "alanine_md_water", MethodKind.OPENMM_MD,
        {"platform_name": "CPU", "solvate": True, "equilibration_steps": 20, "production_steps": 20, "report_interval": 20}))
    # Execute the typed request from a verified archive in a fresh ledger.
    copper = next(c for c in cases if c["label"] == "emt_cu")
    replay = None
    if copper["bundle_valid"]:
        with ZipFile(copper["bundle_path"]) as archive:
            request = JobRequest.model_validate(json.loads(archive.read("replay_request.json")))
        fresh = workspace / "replay_fresh"
        fresh.mkdir()
        replay_service = ExecutionService(fresh)
        replay_job = replay_service.run(replay_service.submit(request)["id"])
        original_value = next(p["value"] for p in copper["properties"] if p["name"] == "equilibrium_lattice_constant")
        rerun_value = next(p["value"] for p in replay_job["outcome"]["properties"] if p["name"] == "equilibrium_lattice_constant")
        replay = {"state": replay_job["state"], "job_id": replay_job["id"], "original_a0_ang": original_value,
            "rerun_a0_ang": rerun_value, "difference_ang": rerun_value - original_value,
            "matched_within_1e-8_ang": math.isclose(original_value, rerun_value, abs_tol=1e-8)}
    report = {"schema_version": "acdl.local-acceptance/1", "created_utc": datetime.now(timezone.utc).isoformat(),
        "workspace": str(workspace), "cases": cases, "typed_replay": replay,
        "interpretation": "All reported outputs are local model calculations or input rejection; no experimental validation, equilibrium sampling or MDForge free-energy reproduction is inferred."}
    atomic_write(workspace / "acceptance.json", canonical_json(report))
    print(json.dumps({"workspace": str(workspace), "cases": [{"label": c["label"], "state": c["state"], "seconds": round(c["seconds"], 2), "bundle_valid": c["bundle_valid"]} for c in cases], "typed_replay": replay}, indent=2))
    expected = all(c["state"] in {"completed", "inconclusive"} and c["bundle_valid"] for c in cases if c["label"] != "invalid_ring")
    expected = expected and next(c for c in cases if c["label"] == "invalid_ring")["state"] == "blocked"
    expected = expected and bool(replay and replay["matched_within_1e-8_ang"])
    raise SystemExit(0 if expected else 1)


if __name__ == "__main__":
    main()
