import concurrent.futures
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from acdl.core.bundle import ReproducibilityBundle
from acdl.core.execution_plan import ResourceLimits
from acdl.core.storage import Ledger
from acdl.domain import JobRequest, MethodKind, ResearchProject
from acdl.service import ExecutionService


def request(**updates):
    return JobRequest(campaign_id="durability", kind=MethodKind.MATERIALS, parameters={}).model_copy(update=updates)


def test_migration_wal_foreign_keys_and_project_custody(tmp_path):
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    with ledger.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    ledger.add_project(ResearchProject(project_id="copper", question="Compare EMT grid sensitivity"))
    with pytest.raises(ValueError, match="different immutable"):
        ledger.add_project(ResearchProject(project_id="copper", question="Overwrite prior project"))


def test_concurrent_duplicate_submissions_and_worker_claim(tmp_path):
    service = ExecutionService(tmp_path)
    identity = {"request": request().model_dump(mode="json"), "environment": "test_fixture"}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        jobs = list(executor.map(lambda _: service.ledger.submit(request(), identity), range(4)))
    assert len({j["id"] for j in jobs}) == 1
    job_id = jobs[0]["id"]
    started = psutil.Process().create_time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        claims = list(executor.map(lambda n: service.ledger.claim(job_id, f"worker{n}", os.getpid(), started), range(4)))
    assert sum(claims) == 1
    assert service.ledger.recover(now=time.time() + 100) == []  # Never steal from a living owner.
    with pytest.raises(ValueError, match="another worker"):
        service.ledger.transition(job_id, "checking", owner="imposter")


def test_completed_outcome_immutable_idempotent_and_explicit_revision(tmp_path):
    service = ExecutionService(tmp_path)
    job = service.submit(request())
    completed = service.run(job["id"])
    assert completed["state"] == "completed", completed["error"]
    assert ReproducibilityBundle.verify_bundle_archive(completed["outcome"]["bundle_path"])[0]
    assert ExecutionService(tmp_path).submit(request())["id"] == job["id"]
    assert ExecutionService(tmp_path).run(job["id"])["outcome_sha256"] == completed["outcome_sha256"]
    assert len(service.ledger.attempts(job["id"])) == 2
    with service.ledger.connection() as db:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE outcomes SET record_json='{}' WHERE job_id=?", (job["id"],))
    with pytest.raises(ValueError, match="Invalid persisted"):
        service.ledger.transition(job["id"], "queued")
    rerun = service.submit(request(), rerun=True)
    assert rerun["id"] != job["id"] and rerun["revision"] == 2


def test_actual_parent_crash_after_compute_reuses_atomic_stage(tmp_path):
    service = ExecutionService(tmp_path)
    job = service.submit(request())
    code = (
        "import os,sys; from pathlib import Path; from acdl.service import ExecutionService; "
        "s=ExecutionService(Path(sys.argv[1])); "
        "s._publish=lambda *args: os._exit(99); s.run(sys.argv[2])"
    )
    process = subprocess.run([sys.executable, "-c", code, str(tmp_path), job["id"]], timeout=60, capture_output=True)
    assert process.returncode == 99, process.stderr.decode(errors="replace")
    assert service.ledger.get(job["id"])["state"] == "checking"
    assert service.ledger.recover(now=time.time() + 31) == [job["id"]]
    recovered = ExecutionService(tmp_path).resume(job["id"])
    assert recovered["state"] == "completed", recovered["error"]
    attempts = service.ledger.attempts(job["id"])
    assert sum(a["stage"] == "compute" for a in attempts) == 1
    assert any(event["event_type"] == "compute_reused" for event in service.ledger.events(job["id"]))


def test_queue_pause_resume_and_cancel_are_persistent(tmp_path):
    service = ExecutionService(tmp_path)
    job = service.submit(request())
    service.ledger.control(job["id"], "pause")
    assert ExecutionService(tmp_path).ledger.get(job["id"])["state"] == "paused"
    service.ledger.control(job["id"], "pause")
    service.ledger.control(job["id"], "cancel")
    assert ExecutionService(tmp_path).ledger.get(job["id"])["state"] == "cancelled"
    assert not list((tmp_path / ".acdl" / "runs").glob("*"))


def test_code_drift_after_compute_refuses_outcome_publication(tmp_path, monkeypatch):
    service = ExecutionService(tmp_path)
    job = service.submit(request())
    publish = service._publish
    def altered_publish(*args):
        monkeypatch.setattr("acdl.service.code_identity", lambda: {"changed": True})
        return publish(*args)
    monkeypatch.setattr(service, "_publish", altered_publish)
    result = service.run(job["id"])
    assert result["state"] == "failed"
    assert result["outcome"] is None
    assert "changed during computation" in result["error"]["message"]
    assert list((tmp_path / ".acdl" / "runs" / job["id"]).glob("compute_*/compute_complete.json"))


def test_walltime_limit_stops_isolated_worker(tmp_path):
    service = ExecutionService(tmp_path)
    limited = request(limits=ResourceLimits(max_walltime_seconds=1, max_cpu_cores=1, max_memory_mb=2048, max_disk_mb=64))
    job = service.submit(limited)
    result = service.run(job["id"])
    assert result["state"] == "failed"
    assert result["error"]["classification"] == "RESOURCE_LIMIT"
    assert result["outcome"] is None


def test_policy_and_extra_parameters_rejected(tmp_path):
    service = ExecutionService(tmp_path)
    with pytest.raises(ValueError, match="policy"):
        service.submit(request(limits=ResourceLimits(max_cpu_cores=8)))
    with pytest.raises(ValueError, match="Unsupported method parameters"):
        service.submit(request(parameters={"shell_command": "whoami"}))
