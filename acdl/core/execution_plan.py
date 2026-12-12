"""Execution planning and human-in-the-loop governance for ACDL.

Every workflow must generate a validated, machine-readable ExecutionPlan before
any compute or tool execution begins.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


class ActionType(str, Enum):
    LOCAL_COMPUTE = "local_compute"
    LOCAL_DATA_READ = "local_data_read"
    EXTERNAL_API_READ = "external_api_read"
    CHARGEABLE_SERVICE = "chargeable_service"
    WETLAB_SYNTHESIS_ORDER = "wetlab_synthesis_order"
    DESTRUCTIVE_CLEANUP = "destructive_cleanup"
    SECURITY_OR_CREDENTIAL_CHANGE = "security_or_credential_change"


class ResourceLimits(BaseModel):
    """Resource bounds enforced for computational jobs."""

    max_walltime_seconds: int = Field(default=300, ge=1, le=86400)
    max_cpu_cores: int = Field(default=4, ge=1, le=128)
    max_memory_mb: int = Field(default=4096, ge=128, le=262144)
    max_disk_mb: int = Field(default=2048, ge=64, le=1048576)
    max_retries: int = Field(default=2, ge=0, le=10)
    authorized_external_spend_usd: float = Field(default=0.0, ge=0.0)


class ExecutionStagePlan(BaseModel):
    """Specification of an individual stage in the campaign execution plan."""

    stage_id: str
    name: str
    action_type: ActionType
    engine_or_tool: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    expected_outputs: List[str] = Field(default_factory=list)
    stop_conditions: List[str] = Field(default_factory=list)
    requires_approval: bool = False
    approved: bool = False
    approver: Optional[str] = None

    def approve(self, approver: str = "authorized_scientist") -> None:
        self.approved = True
        self.approver = approver


class ExecutionPlan(BaseModel):
    """Complete machine-readable execution plan generated prior to job submission."""

    plan_id: str
    campaign_id: str
    purpose: str
    question: str
    scientific_rationale: str
    resource_limits: ResourceLimits = Field(default_factory=ResourceLimits)
    stages: List[ExecutionStagePlan] = Field(default_factory=list)
    created_at_utc: str
    approved: bool = False

    @model_validator(mode="after")
    def validate_safety_and_approval_rules(self) -> "ExecutionPlan":
        """Enforces Section 7 governance: chargeable/wetlab/destructive actions MUST require approval."""
        for stage in self.stages:
            if stage.action_type in {
                ActionType.CHARGEABLE_SERVICE,
                ActionType.WETLAB_SYNTHESIS_ORDER,
                ActionType.DESTRUCTIVE_CLEANUP,
                ActionType.SECURITY_OR_CREDENTIAL_CHANGE,
            }:
                stage.requires_approval = True
        return self

    def approve_all(self, approver: str = "authorized_scientist") -> None:
        """Explicit human approval authorizing all stages."""
        self.approved = True
        for stage in self.stages:
            stage.approve(approver=approver)

    def is_executable(self) -> tuple[bool, Optional[str]]:
        """Verify whether all approval gates are satisfied before execution."""
        for stage in self.stages:
            if stage.requires_approval and not stage.approved:
                return False, f"Stage '{stage.name}' ({stage.action_type.value}) requires explicit human approval."
        return True, None
