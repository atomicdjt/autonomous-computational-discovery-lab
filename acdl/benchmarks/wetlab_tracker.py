"""Wet-Lab Milestone Tracker for ACDL.

Section 9: Acceptance criteria for 'one system confirmed by wet lab'.
Tracks prospective experimental confirmation status with zero fabrication.
When no live wet-lab robot or validated assay record exists, the milestone is
strictly and unambiguously marked as PENDING.
"""

from enum import Enum
import math
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class MilestoneStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SUBMITTED_FOR_REVIEW = "submitted_for_review"
    CONFIRMED = "confirmed"
    BLOCKED = "blocked"


class WetLabMilestoneRequirement(BaseModel):
    requirement_id: str
    description: str
    satisfied: bool
    evidence_notes: Optional[str] = None


class WetLabMilestoneRecord(BaseModel):
    milestone_id: str = "wetlab_milestone_01"
    title: str = "Exact Physical System Wet-Lab Corroboration"
    status: MilestoneStatus = MilestoneStatus.PENDING
    submission_status: Optional[MilestoneStatus] = None
    submitted_claims: Dict[str, Any] = Field(default_factory=dict)
    target_entity: str = "Bromantane (N-(4-bromophenyl)adamantan-2-amine) or prospective drug candidate"
    host_or_receptor: str = "Cucurbit[7]uril (CB[7]) or designated protein target"
    target_property: str = "Binding affinity (Kd / Ka) or standard free energy of binding (Delta G)"
    required_protocol: str = "Direct biophysical binding assay (e.g. ITC, SPR, or NMR competition titration) with documented controls and replicates"
    required_conditions: str = "Declared buffer, pH, temperature (e.g. 298.15 K), ionic strength"
    requirements: List[WetLabMilestoneRequirement] = Field(
        default_factory=lambda: [
            WetLabMilestoneRequirement(
                requirement_id="req_exact_system",
                description="Exact physical chemical entity pair matched between prediction and experiment (no analogue substitution).",
                satisfied=False,
                evidence_notes="Pending: Requires synthesis/purchase and verification of identical batch.",
            ),
            WetLabMilestoneRequirement(
                requirement_id="req_blinded_prospective",
                description="Prediction logged and locked in immutable manifest BEFORE experimental measurement readout.",
                satisfied=False,
                evidence_notes="Pending: Retrospective published literature does not qualify as prospective blinded trial.",
            ),
            WetLabMilestoneRequirement(
                requirement_id="req_replicate_controls",
                description="At least 3 independent experimental replicates with negative/positive assay controls and quantified experimental error.",
                satisfied=False,
                evidence_notes="Pending: No connected wet-lab robot or certified partner facility.",
            ),
            WetLabMilestoneRequirement(
                requirement_id="req_raw_data_link",
                description="Machine-readable raw titration curves or spectra linked directly in provenance graph.",
                satisfied=False,
                evidence_notes="Pending: Awaiting experimental data upload.",
            ),
        ]
    )
    blockers: List[str] = Field(
        default_factory=lambda: [
            "No authorized automated liquid handler or wet-lab robotics connector configured on this host.",
            "No active contract research organization (CRO) integration or partner institutional credentials.",
            "Historical published papers provide retrospective comparison, but cannot fulfill prospective wet-lab milestone.",
        ]
    )
    actionable_next_steps: List[str] = Field(
        default_factory=lambda: [
            "Submit computational candidate (e.g. Bromantane or novel ligand) to authorized assay partner.",
            "Register prospective pre-experimental prediction hash in ACDL campaign manifest.",
            "Retain raw assay titration data under authorized custody; submit its SHA-256 and metadata for independent review with `acdl wetlab ingest`.",
        ]
    )


class WetLabMilestoneTracker:
    """Audits and manages the wet-lab milestone state."""

    def __init__(self):
        self.record = WetLabMilestoneRecord()

    def get_status(self) -> WetLabMilestoneRecord:
        return self.record

    def audit_claim(self, claimed_status: str) -> tuple[bool, str]:
        """Audits any attempt to claim 'confirmed' status. Rejects without real wet-lab evidence."""
        if claimed_status == MilestoneStatus.CONFIRMED.value:
            return False, "Cannot claim 'confirmed': independent custody and protocol review are unavailable. Milestone remains PENDING."
        return True, "Audit passed."

    def ingest_experimental_data(
        self,
        entity_name: str,
        host_or_target: str,
        property_name: str,
        measured_value: float,
        units: str,
        replicates_count: int,
        controls_passed: bool,
        protocol_description: str,
        raw_data_sha256: str,
        prospective_prediction_hash: Optional[str] = None,
        is_retrospective_literature: bool = False,
    ) -> tuple[MilestoneStatus, List[str]]:
        """Audits uploaded wet-lab assay data against the 4 strict acceptance requirements.

        Section 9 & 12: Zero unearned confirmation.
        - Retrospective literature is flagged and rejected for prospective qualification.
        - Requires >= 3 replicates and verified positive/negative assay controls.
        - Requires machine-readable raw titration / spectra SHA-256 hash.
        """
        self.record.submitted_claims = {
            "entity_name": entity_name, "host_or_target": host_or_target,
            "property_name": property_name, "measured_value": measured_value,
            "units": units, "replicates_count": replicates_count,
            "controls_passed": controls_passed, "protocol_description": protocol_description,
            "raw_data_sha256": raw_data_sha256,
            "prospective_prediction_hash": prospective_prediction_hash,
            "is_retrospective_literature": is_retrospective_literature,
        }
        hash_ok = lambda value: isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) is not None
        complete = (
            bool(entity_name.strip() and host_or_target.strip() and property_name.strip() and units.strip() and protocol_description.strip())
            and math.isfinite(measured_value) and replicates_count >= 3 and controls_passed
            and hash_ok(raw_data_sha256) and hash_ok(prospective_prediction_hash)
            and not is_retrospective_literature
        )
        self.record.status = MilestoneStatus.PENDING
        self.record.submission_status = MilestoneStatus.SUBMITTED_FOR_REVIEW if complete else None
        for requirement in self.record.requirements:
            requirement.satisfied = False
            requirement.evidence_notes = "Submitted claims require independent custody, identity, chronology, raw-data and protocol review."
        return self.record.status, [
            "Retrospective literature does not meet the prospective milestone." if is_retrospective_literature else "Submission fields recorded; they are not authenticated experimental evidence.",
            "SUBMITTED_FOR_REVIEW: complete claims await independent review." if complete else "Incomplete submission: exact fields, finite value, controls/replicates and full SHA-256 hashes required.",
            "Milestone remains PENDING. A hash string or manual checklist cannot establish wet-lab corroboration.",
        ]
