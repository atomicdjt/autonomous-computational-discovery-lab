"""Real local UI/API path: project context, bounded execution, evidence publication."""
import hashlib
import time
from pathlib import Path

from fastapi.testclient import TestClient

from acdl.ui.app import create_app


def test_workspace_navigation_security_and_scientist_journey(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        for path in ("/", "/new", "/research", "/capabilities", "/evidence", "/static/workspace.css", "/static/workspace.js"):
            response = client.get(path)
            assert response.status_code == 200, (path, response.text[:200])
            assert response.headers["content-security-policy"].startswith("default-src 'self'")
        token = client.get("/api/session").json()["csrf_token"]
        project = {"project_id": "eos_ui_study", "title": "Copper EOS", "question": "Where is the EMT copper energy minimum?",
                   "observable": "Equilibrium lattice parameter", "units": "Å",
                   "hypotheses": ["An interior minimum exists"], "falsification_criteria": ["Minimum falls on grid edge"]}
        assert client.post("/api/projects", json=project).status_code == 403
        assert client.post("/api/projects", json=project, headers={"x-acdl-csrf": token, "origin": "http://evil.example"}).status_code == 403
        assert client.post("/api/projects", json=project, headers={"x-acdl-csrf": token}).status_code == 200
        assert "Copper EOS" in client.get("/research").text
        request = {"campaign_id": "ui_cu", "project_id": "eos_ui_study", "kind": "materials_eos",
                   "question": "Where is the EMT copper energy minimum?",
                   "parameters": {"element": "Cu", "num_points": 7}}
        headers = {"x-acdl-csrf": token}
        assert client.post("/api/plans", json=request, headers=headers).status_code == 200
        response = client.post("/api/jobs", json=request, headers=headers)
        assert response.status_code == 200, response.text
        job_id = response.json()["id"]
        deadline = time.monotonic() + 50
        while time.monotonic() < deadline:
            detail = client.get(f"/api/jobs/{job_id}").json()
            if detail["state"] in {"completed", "inconclusive", "failed", "blocked"}:
                break
            time.sleep(0.2)
        assert detail["state"] == "completed", detail.get("error")
        outcome = detail["outcome"]
        assert 3.4 < outcome["properties"][0]["value"] < 3.8
        assert len(outcome["checks"]) >= 3
        assert client.get(f"/jobs/{job_id}").status_code == 200
        assert client.get(f"/api/jobs/{job_id}/artifact/result.json").status_code == 200
        assert client.get(f"/api/jobs/{job_id}/artifact/../plan.json").status_code != 200
        archive = client.get(f"/api/jobs/{job_id}/bundle")
        assert archive.status_code == 200 and archive.content.startswith(b"PK")
        assert hashlib.sha256(archive.content).hexdigest() == outcome["bundle_sha256"]
        audit = client.get(f"/api/jobs/{job_id}/verify").json()
        assert audit["valid"] and audit["audit"]["matches_ledger_sha256"]
        # The browser must not serve a locally altered loose artifact as though
        # it were the immutable artifact published in the verified archive.
        (Path(outcome["compute_directory"]) / "result.json").write_text("{}", encoding="utf-8")
        assert client.get(f"/api/jobs/{job_id}/artifact/result.json").status_code == 409
        assert client.get(f"/api/jobs/{job_id}/bundle").status_code == 200


def test_no_arbitrary_execution_or_source_url_from_api(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        token = client.get("/api/session").json()["csrf_token"]
        headers = {"x-acdl-csrf": token}
        request = {"campaign_id": "reject_url", "kind": "molecular_conformers", "parameters": {"smiles": "CC", "shell": "whoami"}}
        assert client.post("/api/jobs", json=request, headers=headers).status_code == 422
        source = {"campaign_id": "reject_source", "provider": "pubchem", "identifier": "http://127.0.0.1/private"}
        assert client.post("/api/source-molecule", json=source, headers=headers).status_code == 422
