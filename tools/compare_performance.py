"""Compare the historical pre-takeover and current identical workflow inputs.

Elapsed time includes process startup, SQLite commit, charts and verified bundle.
It is intentionally a small observational comparison, not a speed claim.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from acdl.core.serialization import atomic_write, canonical_json
from acdl.workflows.materials_campaign import MaterialsCampaignConfig, MaterialsCampaignRunner
from acdl.workflows.molecular_campaign import MolecularCampaignConfig, MolecularCampaignRunner


def main():
    root = Path(__file__).resolve().parents[1]
    prior = json.loads((root / "docs/audits/baseline/snapshot.json").read_text(encoding="utf-8"))
    workspace = root / "demonstrations" / ("performance_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"))
    workspace.mkdir(parents=True, exist_ok=False)
    cases = []
    for name, config, runner in [
        ("materials", MaterialsCampaignConfig(campaign_id="baseline_cu", workspace_dir=workspace), MaterialsCampaignRunner),
        ("molecular", MolecularCampaignConfig(campaign_id="baseline_aspirin", workspace_dir=workspace), MolecularCampaignRunner),
    ]:
        start = time.monotonic()
        result = runner(config).run()
        elapsed = time.monotonic() - start
        cases.append({"name": name, "historical_seconds": prior["calculations"][name]["seconds"], "current_seconds": elapsed,
            "historical_state": prior["calculations"][name]["state"], "current_state": result.state.value,
            "comparability": "Same workflow defaults and host; single historical and current observations, no distribution or speedup claim.",
            "current_job_id": result.job_id})
    report = {"created_utc": datetime.now(timezone.utc).isoformat(), "workspace": str(workspace), "cases": cases,
        "interpretation": "Current wall time includes isolated worker startup, persistence, charts and bundle verification; the original workflow was an in-process call."}
    atomic_write(root / "docs/audits/performance-current.json", canonical_json(report))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
