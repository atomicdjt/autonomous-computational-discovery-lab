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
from acdl.engines.materials_ase import MaterialsEOSResult
from acdl.service import ExecutionService


class MaterialsCampaignConfig(BaseModel):
    campaign_id: str
    element: str = "Cu"
    crystal_structure: str = "fcc"
    lattice_guess: float = 3.6
    strain_range: float = 0.05
    points: int = 7
    question: str = ""
    workspace_dir: Path = Field(default_factory=Path.cwd)


class MaterialsCampaignResult(BaseModel):
    campaign_id: str
    state: WorkflowState
    question: str
    rationale: str
    eos_result: MaterialsEOSResult | None = None
    properties: list[ScientificPropertyRecord] = Field(default_factory=list)
    execution_plan: ExecutionPlan
    provenance_graph: dict[str, Any] = Field(default_factory=dict)
    bundle_path: str | None = None
    blocker_message: str | None = None
    error_message: str | None = None
    job_id: str | None = None
    completed_at_utc: str


class MaterialsCampaignRunner:
    def __init__(self, config: MaterialsCampaignConfig):
        self.config = config
        self.service = ExecutionService(config.workspace_dir)

    def run(self) -> MaterialsCampaignResult:
        config = self.config
        question = config.question or f"What static EMT equilibrium lattice constant and isotropic bulk curvature are obtained for {config.element} FCC?"
        request = JobRequest(campaign_id=config.campaign_id, kind=MethodKind.MATERIALS, question=question,
            parameters={"element": config.element, "crystal_structure": config.crystal_structure,
                "lattice_constant_guess": config.lattice_guess, "strain_range": config.strain_range, "num_points": config.points})
        plan = self.service.plan(request, uuid4().hex)
        try:
            submitted = self.service.submit(request)
        except ValueError as exc:
            return MaterialsCampaignResult(campaign_id=config.campaign_id, state=WorkflowState.BLOCKED,
                question=question, rationale=plan.scientific_rationale, execution_plan=plan,
                blocker_message=str(exc), completed_at_utc=utc_now())
        job = self.service.run(submitted["id"])
        outcome = job.get("outcome") or {}
        plan_file = self.service.data_dir / "runs" / job["id"] / "plan.json"
        if plan_file.exists():
            plan = ExecutionPlan.model_validate_json(plan_file.read_text(encoding="utf-8"))
        error = (job.get("error") or {}).get("message")
        return MaterialsCampaignResult(campaign_id=config.campaign_id, state=WorkflowState(job["state"]),
            question=question, rationale=plan.scientific_rationale, execution_plan=plan,
            eos_result=MaterialsEOSResult.model_validate(outcome["result"]) if outcome else None,
            properties=outcome.get("properties", []), provenance_graph=outcome.get("provenance", {}),
            bundle_path=outcome.get("bundle_path"), blocker_message=error if job["state"] == "blocked" else None,
            error_message=error if job["state"] == "failed" else None, job_id=job["id"], completed_at_utc=job["updated_utc"])
