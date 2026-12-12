"""SQLite WAL ledger, atomic job claims, immutable outcomes and recovery."""
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

from acdl.core.serialization import canonical_json, digest_json
from acdl.domain import Candidate, JobRequest, ResearchProject


TERMINAL = {"completed", "inconclusive", "failed", "blocked", "cancelled"}
TRANSITIONS = {
    "queued": {"running", "cancelled", "paused"},
    "running": {"checking", "failed", "blocked", "cancelled", "paused"},
    "checking": {"completed", "inconclusive", "failed", "paused", "cancelled"},
    "paused": {"queued", "cancelled"},
}

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, record_json TEXT NOT NULL, created_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidates(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), identity TEXT NOT NULL, record_json TEXT NOT NULL, UNIQUE(project_id,identity));
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, project_id TEXT NOT NULL REFERENCES projects(id),
 identity_hash TEXT NOT NULL, identity_json TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1), request_json TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','checking','completed','inconclusive','failed','blocked','cancelled','paused')),
 created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL, owner TEXT, owner_pid INTEGER, owner_started REAL,
 lease_until REAL, control TEXT CHECK(control IN ('cancel','pause') OR control IS NULL),
 error_json TEXT, UNIQUE(identity_hash,revision));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id), timestamp_utc TEXT NOT NULL, event_type TEXT NOT NULL, data_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id), stage TEXT NOT NULL, owner TEXT NOT NULL, started_utc TEXT NOT NULL, ended_utc TEXT, status TEXT NOT NULL, details_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outcomes(job_id TEXT PRIMARY KEY REFERENCES jobs(id), record_json TEXT NOT NULL, sha256 TEXT NOT NULL, created_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS artifacts(job_id TEXT NOT NULL REFERENCES outcomes(job_id), path TEXT NOT NULL, sha256 TEXT NOT NULL, role TEXT NOT NULL, PRIMARY KEY(job_id,path));
CREATE TABLE IF NOT EXISTS properties(job_id TEXT NOT NULL REFERENCES outcomes(job_id), property_id TEXT NOT NULL, record_json TEXT NOT NULL, PRIMARY KEY(job_id,property_id));
CREATE TABLE IF NOT EXISTS sources(sha256 TEXT PRIMARY KEY, record_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS job_sources(job_id TEXT NOT NULL REFERENCES jobs(id), source_sha256 TEXT NOT NULL REFERENCES sources(sha256), PRIMARY KEY(job_id,source_sha256));
CREATE TABLE IF NOT EXISTS legacy_archives(sha256 TEXT PRIMARY KEY, path TEXT NOT NULL, audit_json TEXT NOT NULL, imported_utc TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS immutable_outcomes_update BEFORE UPDATE ON outcomes BEGIN SELECT RAISE(ABORT,'outcomes are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_outcomes_delete BEFORE DELETE ON outcomes BEGIN SELECT RAISE(ABORT,'outcomes are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_terminal_jobs BEFORE UPDATE ON jobs WHEN OLD.state IN ('completed','inconclusive','failed','blocked','cancelled') BEGIN SELECT RAISE(ABORT,'terminal job is immutable; submit a new revision'); END;
CREATE TRIGGER IF NOT EXISTS immutable_events_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_events_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'events are append-only'); END;
PRAGMA user_version=1;
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def process_alive(pid: int | None, started: float | None) -> bool:
    if not pid or started is None:
        return False
    try:
        p = psutil.Process(pid)
        return abs(p.create_time() - started) < 0.1 and p.is_running()
    except psutil.Error:
        return False


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise ValueError(f"Unsupported database schema {version}; newer ACDL required")
            if version == 0:
                db.executescript("BEGIN EXCLUSIVE;" + SCHEMA_V1 + "COMMIT;")
        self.add_project(ResearchProject())

    @contextmanager
    def connection(self, *, write: bool = False):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    def add_project(self, record: ResearchProject) -> dict:
        with self.connection(write=True) as db:
            db.execute("INSERT OR IGNORE INTO projects VALUES(?,?,?)", (record.project_id, record.model_dump_json(), utc_now()))
            stored = db.execute("SELECT record_json FROM projects WHERE id=?", (record.project_id,)).fetchone()[0]
            if record.project_id != "local" and json.loads(stored) != record.model_dump(mode="json"):
                raise ValueError("Project ID already belongs to a different immutable project record")
        return json.loads(stored)

    def projects(self) -> list[dict]:
        with self.connection() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT record_json FROM projects ORDER BY created_utc")]

    def add_candidate(self, candidate: Candidate) -> dict:
        with self.connection(write=True) as db:
            db.execute("INSERT INTO candidates VALUES(?,?,?,?)", (candidate.candidate_id, candidate.project_id, candidate.identity, candidate.model_dump_json()))
        return candidate.model_dump(mode="json")

    def candidates(self, project_id: str | None = None) -> list[dict]:
        with self.connection() as db:
            query = "SELECT record_json FROM candidates" + (" WHERE project_id=?" if project_id else "")
            return [json.loads(r[0]) for r in db.execute(query, (project_id,) if project_id else ())]

    def submit(self, request: JobRequest, identity: dict, *, rerun: bool = False) -> dict:
        key = digest_json(identity)
        with self.connection(write=True) as db:
            prior = db.execute("SELECT * FROM jobs WHERE identity_hash=? ORDER BY revision DESC LIMIT 1", (key,)).fetchone()
            if prior and not rerun:
                return self._job(prior)
            revision = prior["revision"] + 1 if prior else 1
            job_id, now = uuid.uuid4().hex, utc_now()
            db.execute("INSERT INTO jobs(id,campaign_id,project_id,identity_hash,identity_json,revision,request_json,state,created_utc,updated_utc) VALUES(?,?,?,?,?,?,?,'queued',?,?)",
                (job_id, request.campaign_id, request.project_id, key, canonical_json(identity), revision, request.model_dump_json(), now, now))
            for source in request.source_records:
                source_hash = digest_json(source)
                db.execute("INSERT OR IGNORE INTO sources VALUES(?,?)", (source_hash, canonical_json(source)))
                db.execute("INSERT INTO job_sources VALUES(?,?)", (job_id, source_hash))
            self._event(db, job_id, "submitted", {"identity_hash": key, "revision": revision, "plan": request.model_dump(mode="json")})
        return self.get(job_id)

    @staticmethod
    def _job(row) -> dict:
        result = dict(row)
        result["request"] = json.loads(result.pop("request_json"))
        result["identity"] = json.loads(result.pop("identity_json"))
        error = result.pop("error_json")
        result["error"] = json.loads(error) if error else None
        return result

    def get(self, job_id: str) -> dict:
        with self.connection() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(f"Unknown job {job_id}")
            result = self._job(row)
            outcome = db.execute("SELECT record_json,sha256 FROM outcomes WHERE job_id=?", (job_id,)).fetchone()
            result["outcome"] = json.loads(outcome[0]) if outcome else None
            result["outcome_sha256"] = outcome[1] if outcome else None
            return result

    def list_jobs(self, limit: int = 100) -> list[dict]:
        with self.connection() as db:
            return [self._job(r) for r in db.execute("SELECT * FROM jobs ORDER BY created_utc DESC LIMIT ?", (min(max(limit, 1), 1000),))]

    @staticmethod
    def _event(db, job_id: str, event_type: str, data: dict) -> None:
        db.execute("INSERT INTO events(job_id,timestamp_utc,event_type,data_json) VALUES(?,?,?,?)", (job_id, utc_now(), event_type, canonical_json(data)))

    def event(self, job_id: str, event_type: str, data: dict) -> None:
        with self.connection(write=True) as db:
            self._event(db, job_id, event_type, data)

    def events(self, job_id: str) -> list[dict]:
        with self.connection() as db:
            return [{**dict(r), "data": json.loads(r["data_json"])} for r in db.execute("SELECT * FROM events WHERE job_id=? ORDER BY id", (job_id,))]

    def claim(self, job_id: str, owner: str, pid: int, started: float, lease_seconds: float = 30) -> bool:
        with self.connection(write=True) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None or row["state"] != "queued":
                return False
            # One active local job across all processes sharing this ledger.
            if db.execute("SELECT 1 FROM jobs WHERE state IN ('running','checking') LIMIT 1").fetchone():
                return False
            db.execute("UPDATE jobs SET state='running',owner=?,owner_pid=?,owner_started=?,lease_until=?,updated_utc=? WHERE id=? AND state='queued'",
                (owner, pid, started, time.time() + lease_seconds, utc_now(), job_id))
            self._event(db, job_id, "transition", {"from": "queued", "to": "running", "owner": owner})
            return True

    def heartbeat(self, job_id: str, owner: str, seconds: float = 30) -> bool:
        with self.connection(write=True) as db:
            result = db.execute("UPDATE jobs SET lease_until=?,updated_utc=? WHERE id=? AND owner=? AND state IN ('running','checking')", (time.time() + seconds, utc_now(), job_id, owner))
            return result.rowcount == 1

    def transition(self, job_id: str, target: str, *, owner: str | None = None, reason: str = "", error: dict | None = None) -> None:
        with self.connection(write=True) as db:
            row = db.execute("SELECT state,owner FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            if target not in TRANSITIONS.get(row["state"], set()):
                raise ValueError(f"Invalid persisted transition {row['state']} -> {target}")
            if row["state"] in {"running", "checking"} and owner != row["owner"]:
                raise ValueError("Job is owned by another worker")
            db.execute("UPDATE jobs SET state=?,updated_utc=?,error_json=?,control=NULL WHERE id=?", (target, utc_now(), canonical_json(error) if error else None, job_id))
            self._event(db, job_id, "transition", {"from": row["state"], "to": target, "reason": reason})

    def control(self, job_id: str, action: str) -> None:
        if action not in {"cancel", "pause"}:
            raise ValueError("Unsupported control")
        job = self.get(job_id)
        if job["state"] == "paused" and action == "pause":
            return
        if job["state"] in {"queued", "paused"}:
            self.transition(job_id, "cancelled" if action == "cancel" else "paused", reason=f"User {action}")
        elif job["state"] not in TERMINAL:
            with self.connection(write=True) as db:
                db.execute("UPDATE jobs SET control=? WHERE id=?", (action, job_id))
                self._event(db, job_id, "control_requested", {"action": action})
        else:
            raise ValueError("Terminal jobs are immutable")

    def recover(self, *, now: float | None = None) -> list[str]:
        now = time.time() if now is None else now
        recovered = []
        with self.connection(write=True) as db:
            rows = db.execute("SELECT * FROM jobs WHERE state IN ('running','checking') AND lease_until < ?", (now,)).fetchall()
            for row in rows:
                if process_alive(row["owner_pid"], row["owner_started"]):
                    continue
                db.execute("UPDATE jobs SET state='paused',owner=NULL,lease_until=NULL,control=NULL,updated_utc=? WHERE id=?", (utc_now(), row["id"]))
                db.execute("UPDATE attempts SET status='interrupted',ended_utc=? WHERE job_id=? AND status='running'", (utc_now(), row["id"]))
                self._event(db, row["id"], "recovered", {"reason": "Expired lease and dead owner; explicit resume required"})
                recovered.append(row["id"])
        return recovered

    def start_attempt(self, job_id: str, owner: str, stage: str) -> int:
        with self.connection(write=True) as db:
            row = db.execute("SELECT owner,state FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None or row["owner"] != owner or row["state"] not in {"running", "checking"}:
                raise ValueError("Cannot start stage without ownership")
            result = db.execute("INSERT INTO attempts(job_id,stage,owner,started_utc,status,details_json) VALUES(?,?,?,?,'running','{}')", (job_id, stage, owner, utc_now()))
            self._event(db, job_id, "stage_started", {"stage": stage, "attempt_id": result.lastrowid})
            return result.lastrowid

    def end_attempt(self, attempt: int, status: str, details: dict) -> None:
        with self.connection(write=True) as db:
            db.execute("UPDATE attempts SET ended_utc=?,status=?,details_json=? WHERE id=? AND status='running'", (utc_now(), status, canonical_json(details), attempt))

    def attempts(self, job_id: str) -> list[dict]:
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM attempts WHERE job_id=? ORDER BY id", (job_id,))]

    def complete(self, job_id: str, owner: str, outcome: dict, artifacts: list[dict]) -> None:
        target = outcome["state"]
        if target not in {"completed", "inconclusive"}:
            raise ValueError("Only checked outcomes may be committed")
        with self.connection(write=True) as db:
            row = db.execute("SELECT owner,state FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None or row["owner"] != owner or row["state"] != "checking":
                raise ValueError("Outcome commit requires checking state and current ownership")
            if db.execute("SELECT control FROM jobs WHERE id=?", (job_id,)).fetchone()[0]:
                raise ValueError("User control requested before outcome publication")
            db.execute("INSERT INTO outcomes VALUES(?,?,?,?)", (job_id, canonical_json(outcome), digest_json(outcome), utc_now()))
            for artifact in artifacts:
                db.execute("INSERT INTO artifacts VALUES(?,?,?,?)", (job_id, artifact["path"], artifact["sha256"], artifact["role"]))
            for property_record in outcome.get("properties", []):
                db.execute("INSERT INTO properties VALUES(?,?,?)", (job_id, property_record["property_id"], canonical_json(property_record)))
            db.execute("UPDATE jobs SET state=?,updated_utc=?,control=NULL WHERE id=?", (target, utc_now(), job_id))
            self._event(db, job_id, "transition", {"from": "checking", "to": target, "outcome_sha256": digest_json(outcome)})
