"""Connectors to separately installed science skills scripts and public databases."""

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional

from acdl.core.evidence import ValidationCheckResult
from acdl.connectors.base import BaseDataConnector, ConnectorMetadata, ConnectorStatus


DEFAULT_SCIENCE_SKILLS_BASE = Path.home() / ".gemini" / "config" / "plugins" / "science" / "skills"


def science_skills_base() -> Path:
    configured = os.environ.get("ACDL_SCIENCE_SKILLS_DIR")
    return Path(configured).expanduser() if configured else DEFAULT_SCIENCE_SKILLS_BASE


class ScienceSkillScriptConnector(BaseDataConnector):
    """Connector interfacing with a local PEP 723 science skill Python script."""

    def __init__(
        self,
        name: str,
        display_name: str,
        category: str,
        relative_script_path: str,
        license_info: str,
        citation: Optional[str] = None,
        permitted_operations: Optional[List[str]] = None,
    ):
        super().__init__(name, display_name, category, license_info, citation)
        self.relative_script_path = relative_script_path
        self.script_path = science_skills_base() / relative_script_path
        self.permitted_operations = permitted_operations or ["query", "fetch", "search"]

    def discover_status(self) -> ConnectorMetadata:
        script_exists = self.script_path.is_file()
        status = ConnectorStatus.REQUESTED if script_exists else ConnectorStatus.ABSENT

        return ConnectorMetadata(
            name=self.name,
            display_name=self.display_name,
            category=self.category,
            status=status,
            version="1.0.0 (PEP 723 script)",
            auth_state="Public REST API / No API key required",
            license=self.license_info,
            permitted_operations=self.permitted_operations,
            script_path=self.relative_script_path if script_exists else None,
            citation=self.citation,
            setup_guidance=None if script_exists else "Set ACDL_SCIENCE_SKILLS_DIR to the installed science-skills directory.",
            smoke_check_passed=False,
            details="Script inventory only; no observed live fetch" if script_exists else "Script missing",
        )

    def run_smoke_check(self) -> ValidationCheckResult:
        if not self.script_path.is_file():
            return ValidationCheckResult(
                check_name=f"{self.name}_script_smoke_check",
                passed=False,
                threshold="Script exists on disk",
                observed_value="File not found",
                scope=f"Availability check for {self.display_name}",
                message="Configure ACDL_SCIENCE_SKILLS_DIR or install the science-skills plugin.",
            )
        # Execute `--help` via uv run to check interpreter resolution
        try:
            res = subprocess.run(
                ["uv", "run", str(self.script_path), "--help"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            passed = res.returncode == 0
            return ValidationCheckResult(
                check_name=f"{self.name}_script_smoke_check",
                passed=passed,
                threshold="Exit code == 0 for --help",
                observed_value=f"Exit code: {res.returncode}",
                scope=f"PEP 723 script execution check for {self.display_name}",
                message=f"Script {self.name} is runnable via uv run." if passed else f"Script failed with stderr: {res.stderr[:200]}",
            )
        except Exception as e:
            return ValidationCheckResult(
                check_name=f"{self.name}_script_smoke_check",
                passed=False,
                scope=f"Execution test for {self.name}",
                message=f"Subprocess raised exception: {str(e)}",
            )


class RequestedAbsentConnector(BaseDataConnector):
    """Explicitly absent/requested connector with actionable setup guidance."""

    def __init__(
        self,
        name: str,
        display_name: str,
        category: str,
        setup_guidance: str,
        citation: Optional[str] = None,
    ):
        super().__init__(name, display_name, category, license_info="Proprietary / Third-party", citation=citation)
        self._setup_guidance = setup_guidance

    def discover_status(self) -> ConnectorMetadata:
        return ConnectorMetadata(
            name=self.name,
            display_name=self.display_name,
            category=self.category,
            status=ConnectorStatus.ABSENT,
            version="not_connected",
            auth_state="Missing API credentials",
            license=self.license_info,
            permitted_operations=[],
            known_cost="Subscription / API quota dependent",
            citation=self.citation,
            setup_guidance=self._setup_guidance,
            smoke_check_passed=False,
            details=f"Connector is requested but currently absent from this environment. {self._setup_guidance}",
        )

    def run_smoke_check(self) -> ValidationCheckResult:
        return ValidationCheckResult(
            check_name=f"{self.name}_availability_smoke_check",
            passed=False,
            threshold="Service connected and authorized",
            observed_value="Status: absent",
            scope=f"Pre-flight verification for {self.display_name}",
            message=f"{self.display_name} is absent. {self._setup_guidance}",
        )
