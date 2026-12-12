"""Base classes and contracts for scientific computational engines.

Every engine adapter must strictly report its actual availability status on the host,
its verified capabilities, input deck formats, and smoke check results.
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from acdl.core.evidence import ValidationCheckResult


class EngineStatus(str, Enum):
    AVAILABLE = "available"
    NOT_INSTALLED = "not_installed"
    NOT_CONFIGURED = "not_configured"
    LICENSE_UNRESOLVED = "license_unresolved"
    SMOKE_CHECK_FAILED = "smoke_check_failed"
    BLOCKED = "blocked"


class EngineCapability(str, Enum):
    CRYSTAL_EOS = "crystal_eos"
    CRYSTAL_GEOMETRY_OPTIMIZATION = "crystal_geometry_optimization"
    CONFORMER_GENERATION = "conformer_generation"
    MOLECULAR_MECHANICS = "molecular_mechanics"
    MOLECULAR_DYNAMICS = "molecular_dynamics"
    DFT_PERIODIC = "dft_periodic"
    DFT_MOLECULAR = "dft_molecular"
    SEMIEMPIRICAL = "semiempirical"
    SCHEDULER_HPC = "scheduler_hpc"
    CLOUD_CHEMISTRY = "cloud_chemistry"
    CHEMINFORMATICS_DESCRIPTORS = "cheminformatics_descriptors"


class EngineMetadata(BaseModel):
    name: str
    display_name: str
    version: str
    status: EngineStatus
    capabilities: List[EngineCapability] = Field(default_factory=list)
    license: str
    executable_path: Optional[str] = None
    missing_prerequisites: List[str] = Field(default_factory=list)
    setup_guidance: Optional[str] = None
    smoke_check_passed: bool = False
    smoke_check_details: Optional[str] = None


class BaseEngineAdapter(ABC):
    """Abstract contract for all computational engine adapters."""

    def __init__(self, name: str, display_name: str, license_info: str):
        self.name = name
        self.display_name = display_name
        self.license_info = license_info

    @abstractmethod
    def discover_status(self) -> EngineMetadata:
        """Inspects host environment and returns verified metadata and availability status."""
        pass

    @abstractmethod
    def run_smoke_check(self) -> ValidationCheckResult:
        """Executes a minimal known-answer calculation to verify execution and numerical soundness."""
        pass
