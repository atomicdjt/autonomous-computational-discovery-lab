"""Loopback-only FastAPI workspace with token-protected mutations."""
import hashlib
import json
import secrets
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from acdl.benchmarks.mdforge_cb7 import MDForgeBenchmarkResult
from acdl.benchmarks.wetlab_tracker import WetLabMilestoneTracker
from acdl.connectors.public_data import DESTINATIONS, PublicDataConnector, SourceError, source_molecular_request
from acdl.connectors.registry import GLOBAL_CONNECTOR_REGISTRY
from acdl.core.bundle import ReproducibilityBundle
from acdl.core.serialization import safe_relative_path
from acdl.domain import Candidate, JobRequest, METHOD_CATALOG, ResearchProject
from acdl.engines.registry import GLOBAL_ENGINE_REGISTRY
from acdl.service import ExecutionService, validated_parameters


ROOT = Path(__file__).resolve().parent


def create_app(workspace: Path) -> FastAPI:
    service = ExecutionService(workspace)
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="acdl-local-jobs")
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        yield
        pool.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="ACDL local scientific workspace", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.service = service
    app.state.executor = pool
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    templates = Jinja2Templates(directory=ROOT / "templates")

    @app.middleware("http")
    async def local_security(request: Request, call_next):
        origin = request.headers.get("origin")
        expected_origin = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if origin and origin != expected_origin:
            return JSONResponse({"detail": "Cross-origin requests are disabled for this local workspace"}, status_code=403)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            received = request.headers.get("x-acdl-csrf", "")
            if not secrets.compare_digest(received, token):
                return JSONResponse({"detail": "Valid local session token required"}, status_code=403)
            try:
                size = int(request.headers.get("content-length", "0"))
            except ValueError:
                return JSONResponse({"detail": "Invalid content length"}, status_code=400)
            if size > 4 * 1024 * 1024 or len(await request.body()) > 4 * 1024 * 1024:
                return JSONResponse({"detail": "Request exceeds 4 MiB"}, status_code=413)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ValueError)
    async def invalid_value(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(KeyError)
    async def missing_record(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(SourceError)
    async def source_failure(request, exc):
        return JSONResponse({"detail": str(exc), "source_status": exc.status.value}, status_code=502)

    def page(request, template, **context):
        return templates.TemplateResponse(request=request, name=template, context={
            "csrf": token, "projects": service.ledger.projects(), "methods": METHOD_CATALOG,
            "workspace": str(service.workspace), **context})

    def checked_archive(outcome):
        archive = Path(outcome["bundle_path"])
        if not archive.is_file() or archive.is_symlink():
            raise HTTPException(409, "Published evidence archive is missing or replaced")
        digest = hashlib.sha256()
        with archive.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != outcome["bundle_sha256"]:
            raise HTTPException(409, "Published evidence archive no longer matches the immutable ledger hash")
        return archive

    @app.get("/")
    def overview(request: Request):
        jobs = service.ledger.list_jobs()
        return page(request, "overview.html", jobs=jobs, active="overview", candidates=service.ledger.candidates(),
            counts={state: sum(j["state"] == state for j in jobs) for state in {"completed", "inconclusive", "queued", "running", "failed", "blocked"}})

    @app.get("/new")
    def new_campaign(request: Request):
        return page(request, "new.html", active="new")

    @app.get("/jobs/{job_id}")
    def job_page(request: Request, job_id: str):
        job = service.ledger.get(job_id)
        outcome = job.get("outcome")
        artifact_names = []
        if outcome:
            directory = Path(outcome["compute_directory"])
            artifact_names = [p.name for p in sorted(directory.iterdir()) if p.is_file() and not p.name.endswith(".tmp")]
        return page(request, "job.html", active="jobs", job=job, outcome=outcome, artifacts=artifact_names,
            events=service.ledger.events(job_id), attempts=service.ledger.attempts(job_id))

    @app.get("/capabilities")
    def capability_page(request: Request):
        connectors = []
        for metadata in GLOBAL_CONNECTOR_REGISTRY.list_all_metadata():
            if metadata.name in DESTINATIONS:
                metadata = PublicDataConnector(metadata.name, service.data_dir / "sources").discover_status()
            connectors.append(metadata.model_dump(mode="json"))
        return page(request, "capabilities.html", active="capabilities",
            engines=[e.model_dump(mode="json") for e in GLOBAL_ENGINE_REGISTRY.list_all_metadata()], connectors=connectors)

    @app.get("/research")
    def research_page(request: Request):
        return page(request, "research.html", active="research", candidates=service.ledger.candidates())

    @app.get("/evidence")
    def evidence_page(request: Request):
        return page(request, "evidence.html", active="evidence", mdforge=MDForgeBenchmarkResult().model_dump(mode="json"),
            wetlab=WetLabMilestoneTracker().get_status().model_dump(mode="json"))

    @app.get("/api/session")
    def session():
        return {"csrf_token": token, "binding": "Loopback only; public/remote execution disabled"}

    @app.get("/api/jobs")
    def list_jobs():
        return [{"id": j["id"], "campaign_id": j["campaign_id"], "kind": j["request"]["kind"], "state": j["state"],
            "question": j["request"]["question"], "revision": j["revision"], "created_utc": j["created_utc"]} for j in service.ledger.list_jobs()]

    @app.post("/api/plans")
    def inspect_plan(request: JobRequest):
        request = request.model_copy(update={"parameters": validated_parameters(request.kind, request.parameters)})
        return service.plan(request, "preview").model_dump(mode="json")

    @app.post("/api/jobs")
    def submit_job(request: JobRequest, run: bool = True, rerun: bool = False):
        if sum(j["state"] == "queued" for j in service.ledger.list_jobs()) >= 100:
            raise HTTPException(429, "Local queue limit reached; complete or cancel queued work")
        job = service.submit(request, rerun=rerun)
        if run:
            pool.submit(service.run, job["id"])
        return {"id": job["id"], "state": job["state"], "url": f"/jobs/{job['id']}"}

    @app.post("/api/source-molecule")
    async def source_molecule(request: Request):
        content = await request.json()
        if not isinstance(content, dict) or set(content) - {"provider", "identifier", "name", "question", "campaign_id", "project_id", "offline", "conformers"}:
            raise ValueError("Unknown source-molecule request fields")
        import asyncio
        plan = await asyncio.to_thread(source_molecular_request, service.workspace, content.get("provider", "pubchem"), str(content.get("identifier", "")),
            campaign_id=content["campaign_id"], project_id=content.get("project_id", "local"), name=content.get("name", "Source molecule"),
            question=content.get("question", ""), offline=content.get("offline", False), conformers=content.get("conformers", 5))
        return submit_job(plan)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        job = service.ledger.get(job_id)
        outcome = job.get("outcome")
        return {"id": job_id, "state": job["state"], "error": job["error"], "outcome": outcome, "events": service.ledger.events(job_id)}

    @app.post("/api/jobs/{job_id}/{action}")
    def control_job(job_id: str, action: str):
        if action in {"cancel", "pause"}:
            service.ledger.control(job_id, action)
        elif action in {"run", "resume"}:
            service.ledger.get(job_id)
            pool.submit(service.resume if action == "resume" else service.run, job_id)
        else:
            raise HTTPException(404, "Unknown job action")
        return {"accepted": action, "job_id": job_id}

    @app.get("/api/jobs/{job_id}/log")
    def worker_log(job_id: str):
        service.ledger.get(job_id)
        logs = sorted((service.data_dir / "runs" / job_id).glob("compute_*/worker.log"))
        return {"log": logs[-1].read_text(encoding="utf-8", errors="replace")[-100_000:] if logs else "Worker has not started."}

    @app.get("/api/jobs/{job_id}/bundle")
    def download_bundle(job_id: str):
        outcome = service.ledger.get(job_id)["outcome"]
        if not outcome:
            raise HTTPException(409, "No completed evidence bundle")
        archive = checked_archive(outcome)
        return FileResponse(archive, filename=archive.name, media_type="application/zip")

    @app.get("/api/jobs/{job_id}/verify")
    def verify_job_bundle(job_id: str):
        outcome = service.ledger.get(job_id)["outcome"]
        if not outcome:
            raise HTTPException(409, "No completed evidence bundle")
        archive = checked_archive(outcome)
        valid, audit = ReproducibilityBundle.verify_bundle_archive(archive)
        audit["matches_ledger_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest() == outcome["bundle_sha256"]
        return {"valid": valid and audit["matches_ledger_sha256"], "audit": audit}

    @app.get("/api/jobs/{job_id}/artifact/{name}")
    def artifact(job_id: str, name: str):
        outcome = service.ledger.get(job_id)["outcome"]
        if not outcome:
            raise HTTPException(409, "Artifacts are not published until outcome completion")
        safe = safe_relative_path(name)
        if "/" in safe:
            raise ValueError("Artifact name must be one published filename")
        file = Path(outcome["compute_directory"]) / safe
        if not file.is_file() or file.is_symlink():
            raise HTTPException(404, "Artifact not found")
        archive = checked_archive(outcome)
        with ZipFile(archive) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
        expected = next((entry for entry in manifest["entries"] if entry["path"] == f"artifacts/{safe}"), None)
        if expected is None or file.stat().st_size != expected["size_bytes"]:
            raise HTTPException(409, "Artifact is absent from the published manifest or changed size")
        digest = hashlib.sha256()
        with file.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected["sha256"]:
            raise HTTPException(409, "Artifact no longer matches its published SHA-256")
        return FileResponse(file)

    @app.get("/api/projects")
    def projects():
        return service.ledger.projects()

    @app.post("/api/projects")
    def create_project(project: ResearchProject):
        return service.ledger.add_project(project)

    @app.post("/api/candidates")
    def create_candidate(candidate: Candidate):
        return service.ledger.add_candidate(candidate)

    @app.get("/api/compare")
    def compare(left: str, right: str):
        a, b = service.ledger.get(left)["outcome"], service.ledger.get(right)["outcome"]
        if not a or not b:
            raise ValueError("Comparison requires two completed outcome records")
        comparisons = []
        for p in a["properties"]:
            peers = [q for q in b["properties"] if q["name"] == p["name"]]
            if not peers:
                raise ValueError("Property sets are incompatible")
            q = peers[0]
            for key in ("entity_id", "category", "units", "conditions", "method"):
                if p[key] != q[key]:
                    raise ValueError(f"Incompatible comparison: {p['name']} differs in {key}")
            comparisons.append({"property": p["name"], "units": p["units"], "left": p["value"], "right": q["value"], "difference_right_minus_left": q["value"] - p["value"],
                "scope": "Same-identity, same-condition/method numerical comparison; no experimental validation inferred"})
        return {"left": left, "right": right, "comparisons": comparisons}

    return app
