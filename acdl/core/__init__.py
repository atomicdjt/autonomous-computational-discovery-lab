"""Core data models and foundational components for ACDL."""

from acdl.core.evidence import (
    EvidenceState,
    PropertyCategory,
    UncertaintyRecord,
    ConditionsRecord,
    ScientificPropertyRecord,
    ValidationCheckResult,
    ScientificIntegrityError,
    compute_pkd_from_kd,
)

__all__ = [
    "EvidenceState",
    "PropertyCategory",
    "UncertaintyRecord",
    "ConditionsRecord",
    "ScientificPropertyRecord",
    "ValidationCheckResult",
    "ScientificIntegrityError",
    "compute_pkd_from_kd",
]
