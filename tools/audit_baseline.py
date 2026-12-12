"""Capture the unmodified ACDL baseline without overwriting historical bundles."""
import importlib.metadata as metadata
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "audits" / "baseline"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))

from acdl.core.bundle import ReproducibilityBundle
from acdl.core.provenance import get_environment_fingerprint, hash_file_sha256
from acdl.engines.registry import GLOBAL_ENGINE_REGISTRY
from acdl.connectors.registry import GLOBAL_CONNECTOR_REGISTRY
from acdl.workflows.materials_campaign import MaterialsCampaignConfig, MaterialsCampaignRunner
from acdl.workflows.molecular_campaign import MolecularCampaignConfig, MolecularCampaignRunner


def command(args, filename, cwd=ROOT):
    start = time.monotonic()
    run = subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", timeout=180)
    (OUT / filename).write_text(run.stdout + run.stderr, encoding="utf-8")
    return {"command": args, "exit_code": run.returncode, "seconds": time.monotonic() - start, "output": filename}


snapshot = {
    "captured_utc": datetime.now(timezone.utc).isoformat(),
    "git": command(["git", "status", "--short"], "git-status.txt"),
    "history": command(["git", "log", "-5", "--oneline"], "git-history.txt"),
    "environment": get_environment_fingerprint(),
    "packages": {d.metadata['Name']: d.version for d in metadata.distributions()},
    "engines": [m.model_dump(mode="json") for m in GLOBAL_ENGINE_REGISTRY.list_all_metadata()],
    "connectors": [m.model_dump(mode="json") for m in GLOBAL_CONNECTOR_REGISTRY.list_all_metadata()],
    "commands": [], "historical_bundles": [], "calculations": {},
}
for p in sorted((ROOT / "bundles").glob("*.zip")):
    valid, report = ReproducibilityBundle.verify_bundle_archive(p)
    snapshot["historical_bundles"].append({"path": str(p), "sha256": hash_file_sha256(p), "valid": valid, "report": report})
for args, filename in [(["--help"], "cli-help.txt"), (["status"], "status.txt"), (["smoke"], "smoke.txt"),
                       (["benchmark", "mdforge"], "mdforge.txt"), (["wetlab", "status"], "wetlab.txt")]:
    snapshot["commands"].append(command([sys.executable, "-m", "acdl.cli", *args], filename))
for kind, config, runner in [
    ("materials", MaterialsCampaignConfig(campaign_id="baseline_cu", workspace_dir=OUT), MaterialsCampaignRunner),
    ("molecular", MolecularCampaignConfig(campaign_id="baseline_aspirin", workspace_dir=OUT), MolecularCampaignRunner),
]:
    start = time.monotonic()
    result = runner(config).run()
    (OUT / f"{kind}.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")
    snapshot["calculations"][kind] = {"seconds": time.monotonic() - start, "state": result.state.value, "result": f"{kind}.json"}
snapshot["tests"] = command([sys.executable, "-m", "pytest", "-v", "--tb=long"], "pytest.txt")
(OUT / "snapshot.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
print(json.dumps({k: snapshot[k] for k in ['tests', 'calculations']}, indent=2))
