"""Workflow state machine for ACDL campaigns and runs.

States:
- draft
- ready_for_review
- queued
- running
- checking
- completed
- blocked
- failed
- cancelled
- inconclusive
"""

from enum import Enum
from typing import List, Optional, Set
from pydantic import BaseModel, Field
from datetime import datetime, timezone


class WorkflowState(str, Enum):
    DRAFT = "draft"
    READY_FOR_REVIEW = "ready_for_review"
    QUEUED = "queued"
    RUNNING = "running"
    CHECKING = "checking"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INCONCLUSIVE = "inconclusive"
    PAUSED = "paused"


# Valid state transitions
VALID_TRANSITIONS: dict[WorkflowState, Set[WorkflowState]] = {
    WorkflowState.DRAFT: {WorkflowState.READY_FOR_REVIEW, WorkflowState.BLOCKED, WorkflowState.FAILED, WorkflowState.CANCELLED},
    WorkflowState.READY_FOR_REVIEW: {WorkflowState.QUEUED, WorkflowState.BLOCKED, WorkflowState.DRAFT, WorkflowState.FAILED, WorkflowState.CANCELLED},
    WorkflowState.QUEUED: {WorkflowState.RUNNING, WorkflowState.CANCELLED, WorkflowState.BLOCKED, WorkflowState.FAILED},
    WorkflowState.RUNNING: {WorkflowState.CHECKING, WorkflowState.FAILED, WorkflowState.CANCELLED, WorkflowState.BLOCKED, WorkflowState.PAUSED},
    WorkflowState.CHECKING: {WorkflowState.COMPLETED, WorkflowState.INCONCLUSIVE, WorkflowState.FAILED, WorkflowState.BLOCKED},
    WorkflowState.BLOCKED: {WorkflowState.READY_FOR_REVIEW, WorkflowState.DRAFT, WorkflowState.QUEUED, WorkflowState.CANCELLED},
    WorkflowState.COMPLETED: set(),  # Terminal immutable
    WorkflowState.FAILED: {WorkflowState.DRAFT},  # May reopen as new draft
    WorkflowState.CANCELLED: set(),  # Terminal immutable
    WorkflowState.INCONCLUSIVE: {WorkflowState.DRAFT},
    WorkflowState.PAUSED: {WorkflowState.QUEUED, WorkflowState.CANCELLED},
}


class StateTransitionRecord(BaseModel):
    """Audit entry for each state transition."""

    from_state: WorkflowState
    to_state: WorkflowState
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    actor: str = Field(default="system")
    reason: Optional[str] = None


class WorkflowStateMachine(BaseModel):
    """Encapsulates state transitions with strict validation and audit trails."""

    current_state: WorkflowState = Field(default=WorkflowState.DRAFT)
    history: List[StateTransitionRecord] = Field(default_factory=list)

    def can_transition(self, target_state: WorkflowState) -> bool:
        return target_state in VALID_TRANSITIONS.get(self.current_state, set())

    def transition_to(self, target_state: WorkflowState, actor: str = "system", reason: Optional[str] = None) -> WorkflowState:
        if not self.can_transition(target_state):
            raise ValueError(
                f"Invalid workflow state transition: cannot move from '{self.current_state.value}' "
                f"to '{target_state.value}'. Allowed targets: {[s.value for s in VALID_TRANSITIONS.get(self.current_state, set())]}"
            )
        record = StateTransitionRecord(
            from_state=self.current_state,
            to_state=target_state,
            actor=actor,
            reason=reason,
        )
        self.history.append(record)
        self.current_state = target_state
        return self.current_state
