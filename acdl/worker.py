"""Isolated local worker. Executes allowlisted methods, never user-supplied code."""
import argparse
import hashlib
import os
import sys
import threading
import time
from pathlib import Path

from acdl.core.serialization import atomic_write, canonical_json, digest_json, read_json
from acdl.core.storage import process_alive, utc_now
from acdl.domain import JobRequest


def _watch_parent(pid: int, started: float):
    while True:
        time.sleep(0.5)
        if not process_alive(pid, started):
            # Exit a known ACDL worker after its owning service disappears.
            os._exit(75)


def execute(request: JobRequest, directory: Path, job_id: str) -> dict:
    print(f"[{utc_now()}] Executing {request.kind.value}", flush=True)
    params = request.parameters
    kind = request.kind.value
    started = utc_now()
    if kind == "materials_eos":
        from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput
        result = ASEMaterialsEngine().calculate_equation_of_state(MaterialsEOSInput.model_validate(params), job_id).model_dump(mode="json")
    elif kind == "adaptive_eos":
        from acdl.workflows.adaptive_eos import adaptive_eos
        result = adaptive_eos(params, job_id)
    elif kind == "molecular_conformers":
        from acdl.engines.molecular_rdkit import MolecularInput, RDKitMolecularEngine
        result = RDKitMolecularEngine().optimize_and_characterize(MolecularInput.model_validate(params), job_id).model_dump(mode="json")
    elif kind == "openmm_minimize":
        from acdl.engines.molecular_openmm import OpenMMInput, OpenMMMolecularEngine
        result = OpenMMMolecularEngine().minimize_system(OpenMMInput.model_validate(params), job_id).model_dump(mode="json")
    elif kind == "openmm_md":
        from acdl.engines.openmm_md import MDInput, run_md
        result = run_md(MDInput.model_validate(params), directory, job_id).model_dump(mode="json")
    else:
        raise ValueError("Method is not registered")
    from acdl.reporting.artifacts import scientific_artifacts
    scientific_artifacts(kind, result, directory)
    for source in request.source_records:
        atomic_write(directory / f"source_{digest_json(source)[:16]}.json", canonical_json(source))
    result_bytes = canonical_json(result).encode("utf-8")
    atomic_write(directory / "result.json", result_bytes)
    files = [{"path": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "size_bytes": p.stat().st_size}
        for p in sorted(directory.iterdir()) if p.is_file() and p.name not in {"worker.log", "request.json", "compute_complete.json"}]
    envelope = {"job_id": job_id, "request_sha256": digest_json(request.model_dump(mode="json")),
        "result_sha256": hashlib.sha256(result_bytes).hexdigest(), "started_utc": started, "ended_utc": utc_now(), "files": files}
    atomic_write(directory / "compute_complete.json", canonical_json(envelope))
    print(f"[{utc_now()}] Calculation and {len(files)} atomic artifacts completed", flush=True)
    return envelope


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--parent-pid", required=True, type=int)
    parser.add_argument("--parent-started", required=True, type=float)
    args = parser.parse_args()
    threading.Thread(target=_watch_parent, args=(args.parent_pid, args.parent_started), daemon=True).start()
    try:
        execute(JobRequest.model_validate(read_json(args.request, 4 * 1024 * 1024)), args.directory, args.job_id)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        atomic_write(args.directory / "error.json", canonical_json({"type": type(exc).__name__, "message": str(exc)}))
        return 2 if isinstance(exc, ValueError) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
