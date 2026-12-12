"""Compatibility facade over the single durable execution service."""
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from acdl.core.evidence import ScientificPropertyRecord
from acdl.core.execution_plan import ExecutionPlan
from acdl.core.state_machine import WorkflowState
from acdl.core.storage import utc_now
from acdl.domain import JobRequest, MethodKind
from acdl.engines.molecular_rdkit import MolecularResult
from acdl.service import ExecutionService


class MolecularCampaignConfig(BaseModel):
    campaign_id: str
    smiles: str = "CC(=O)Oc1ccccc1C(=O)O"
    name: str = "Aspirin"
    num_conformers: int = 5
    random_seed: int = 42
    question: str = ""
    workspace_dir: Path = Field(default_factory=Path.cwd)


class MolecularCampaignResult(BaseModel):
    campaign_id: str
    state: WorkflowState
    question: str
    rationale: str
    molecular_result: MolecularResult | None = None
    properties: list[ScientificPropertyRecord] = Field(default_factory=list)
    execution_plan: ExecutionPlan
    provenance_graph: dict[str, Any] = Field(default_factory=dict)
    bundle_path: str | None = None
    blocker_message: str | None = None
    error_message: str | None = None
    job_id: str | None = None
    completed_at_utc: str


class MolecularCampaignRunner:
    def __init__(self, config: MolecularCampaignConfig):
        self.config = config
        self.service = ExecutionService(config.workspace_dir)

    def run(self) -> MolecularCampaignResult:
        config = self.config
        question = config.question or f"What MMFF94 conformer potential energies and descriptors are obtained for {config.name}?"
        request = JobRequest(campaign_id=config.campaign_id, kind=MethodKind.MOLECULAR, question=question,
            parameters={"smiles": config.smiles, "name": config.name, "num_conformers": config.num_conformers, "random_seed": config.random_seed})
        plan = self.service.plan(request, uuid4().hex)
        try:
            submitted = self.service.submit(request)
        except ValueError as exc:
            return MolecularCampaignResult(campaign_id=config.campaign_id, state=WorkflowState.BLOCKED,
                question=question, rationale=plan.scientific_rationale, execution_plan=plan,
                blocker_message=str(exc), completed_at_utc=utc_now())
        job = self.service.run(submitted["id"])
        outcome = job.get("outcome") or {}
        plan_file = self.service.data_dir / "runs" / job["id"] / "plan.json"
        if plan_file.exists():
            plan = ExecutionPlan.model_validate_json(plan_file.read_text(encoding="utf-8"))
        error = (job.get("error") or {}).get("message")
        return MolecularCampaignResult(campaign_id=config.campaign_id, state=WorkflowState(job["state"]),
            question=question, rationale=plan.scientific_rationale, execution_plan=plan,
            molecular_result=MolecularResult.model_validate(outcome["result"]) if outcome else None,
            properties=outcome.get("properties", []), provenance_graph=outcome.get("provenance", {}),
            bundle_path=outcome.get("bundle_path"), blocker_message=error if job["state"] == "blocked" else None,
            error_message=error if job["state"] == "failed" else None, job_id=job["id"], completed_at_utc=job["updated_utc"])
