"""Data connector base classes and integration registry specifications.

Section 3: Integration registry for every data source, code, database, compute service.
Records exact installed name, version, interface, availability, auth/license state,
permitted operations, source identity, and citation.
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from acdl.core.evidence import ValidationCheckResult


class ConnectorStatus(str, Enum):
    AVAILABLE = "available"
    REQUESTED = "requested"
    ABSENT = "absent"
    BLOCKED = "blocked"
    AVAILABLE_LIVE = "AVAILABLE_LIVE"
    AVAILABLE_OFFLINE = "AVAILABLE_OFFLINE"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    NOT_INSTALLED = "NOT_INSTALLED"
    RATE_LIMITED = "RATE_LIMITED"
    FAILED = "FAILED"


class ConnectorMetadata(BaseModel):
    name: str
    display_name: str
    category: str = Field(description="'database', 'literature', 'sequence_tool', 'cloud_service'")
    status: ConnectorStatus
    version: str
    auth_state: str
    license: str
    permitted_operations: List[str] = Field(default_factory=list)
    script_path: Optional[str] = None
    known_cost: str = "Free / Open Access"
    citation: Optional[str] = None
    setup_guidance: Optional[str] = None
    smoke_check_passed: bool = False
    details: Optional[str] = None


class BaseDataConnector(ABC):
    """Abstract contract for external databases and literature connectors."""

    def __init__(self, name: str, display_name: str, category: str, license_info: str, citation: Optional[str] = None):
        self.name = name
        self.display_name = display_name
        self.category = category
        self.license_info = license_info
        self.citation = citation

    @abstractmethod
    def discover_status(self) -> ConnectorMetadata:
        pass

    @abstractmethod
    def run_smoke_check(self) -> ValidationCheckResult:
        pass
