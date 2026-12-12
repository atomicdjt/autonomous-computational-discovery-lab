"""Evidence-led Markdown and JSON report generator for ACDL.

Section 2, 10, 13:
Generates comprehensive scientist-facing reports with explicit 7-state evidence badges,
numerical check records, verbatim input deck hashes, uncertainty disclosures,
and wet-lab milestone tracking. Zero fake 'validated' badges.
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from acdl.benchmarks.wetlab_tracker import WetLabMilestoneTracker
from acdl.core.evidence import ScientificPropertyRecord, ValidationCheckResult, validate_calculation_claims
from acdl.core.execution_plan import ActionType, ExecutionPlan
from acdl.domain import METHOD_CATALOG
from acdl.engines.registry import GLOBAL_ENGINE_REGISTRY
from acdl.connectors.registry import GLOBAL_CONNECTOR_REGISTRY


def _planned_method(plan: ExecutionPlan) -> Optional[str]:
    # Durable plans already record the catalog output and compute engine.
    # Resolve that pair so historical plans need no new field.
    stages = [stage for stage in plan.stages if stage.action_type == ActionType.LOCAL_COMPUTE]
    if len(stages) != 1:
        return None
    matches = [kind for kind, method in METHOD_CATALOG.items()
               if method["outputs"] == plan.purpose and method["engine"] == stages[0].engine_or_tool]
    return matches[0] if len(matches) == 1 else None


class EvidenceReportGenerator:
    """Generates auditable scientific reports in Markdown and JSON."""

    @staticmethod
    def generate_property_table_md(
        properties: List[ScientificPropertyRecord], *, checks: Optional[List[ValidationCheckResult]] = None,
        method_kind: Optional[str] = None,
    ) -> str:
        validate_calculation_claims(properties, checks or [], method_kind=method_kind)
        lines = [
            "| Property | Entity | Value | Units | Uncertainty | Evidence State | Method | Checks | Validation scope |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for p in properties:
            unc_str = f"+/- {p.uncertainty.value}" if p.uncertainty.value is not None else "Unquantified"
            checks_str = f"{sum(1 for c in p.checks if c.passed)}/{len(p.checks)} passed" if p.checks else "None"
            lines.append(
                f"| `{p.name}` | {p.entity_name} | **{p.value}** | {p.units} | {unc_str} | "
                f"**{p.evidence_state.badge}** | {p.method} | {checks_str} | {p.validation_scope} |"
            )
        return "\n".join(lines)

    @staticmethod
    def generate_campaign_markdown_report(
        campaign_id: str,
        title: str,
        question: str,
        scientific_rationale: str,
        properties: List[ScientificPropertyRecord],
        execution_plan: ExecutionPlan,
        provenance: Dict[str, Any],
        checks: List[ValidationCheckResult],
        bundle_path: Optional[str] = None,
    ) -> str:
        now_utc = datetime.now(timezone.utc).isoformat()
        md = [
            f"# ACDL Scientific Evidence Report: {title}",
            f"**Campaign ID:** `{campaign_id}` | **Generated:** `{now_utc}`",
            "",
            "## 1. Discovery Question & Rationale",
            f"**Question:** {question}",
            "",
            f"**Scientific Rationale:** {scientific_rationale}",
            "",
            "## 2. Evidence-Graded Scientific Properties",
            "> [!NOTE]",
            "> Properties are classified according to the ACDL 7-state evidence ontology.",
            "> A computed result or numerical convergence within a protocol does **not** establish agreement with nature.",
            "",
            EvidenceReportGenerator.generate_property_table_md(
                properties, checks=checks, method_kind=_planned_method(execution_plan)
            ),
            "",
            "## 3. Numerical & Physical Validity Checks",
        ]

        if checks:
            md.append("| Check Name | Status | Threshold | Observed | Scope | Message |")
            md.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
            for c in checks:
                status_icon = "PASS" if c.passed else "FAIL"
                md.append(f"| `{c.check_name}` | **{status_icon}** | {c.threshold or 'N/A'} | {c.observed_value or 'N/A'} | {c.scope} | {c.message} |")
        else:
            md.append("_No individual check records registered._")

        md.extend([
            "",
            "## 4. Execution Plan & Resource Governance",
            f"- **Wall-Time Limit:** {execution_plan.resource_limits.max_walltime_seconds} s",
            f"- **CPU Cores:** {execution_plan.resource_limits.max_cpu_cores}",
            f"- **Memory Limit:** {execution_plan.resource_limits.max_memory_mb} MB",
            f"- **Authorized External Spend:** ${execution_plan.resource_limits.authorized_external_spend_usd:.2f}",
            "",
            "### Planned Stages:",
        ])
        for st in execution_plan.stages:
            md.append(f"- **[{st.stage_id}] {st.name}**: Engine `{st.engine_or_tool}` ({st.action_type.value})")

        md.extend([
            "",
            "## 5. Provenance & Reproducibility Bundle",
            f"- **W3C PROV Entities:** {len(provenance.get('entity', {}))}",
            f"- **W3C PROV Activities:** {len(provenance.get('activity', {}))}",
            f"- **W3C PROV Agents:** {len(provenance.get('agent', {}))}",
            f"- **Reproducibility Archive:** `{bundle_path or 'Not generated'}`",
            "",
            "---",
            "_Autonomous Computational Discovery Lab (ACDL) Evidence Auditor_",
        ])

        return "\n".join(md)

    @staticmethod
    def generate_campaign_json_report(
        campaign_id: str,
        title: str,
        question: str,
        properties: List[ScientificPropertyRecord],
        execution_plan: ExecutionPlan,
        provenance: Dict[str, Any],
        checks: List[ValidationCheckResult],
        bundle_path: Optional[str] = None,
    ) -> str:
        validate_calculation_claims(properties, checks, method_kind=_planned_method(execution_plan))
        report_data = {
            "campaign_id": campaign_id,
            "title": title,
            "question": question,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "properties": [p.model_dump() for p in properties],
            "checks": [c.model_dump() for c in checks],
            "execution_plan": execution_plan.model_dump(),
            "provenance_w3c": provenance,
            "reproducibility_bundle_path": bundle_path,
        }
        return json.dumps(report_data, indent=2)

    @staticmethod
    def generate_system_audit_report() -> str:
        """Comprehensive audit of host environment, installed engines, and wet-lab status."""
        tracker = WetLabMilestoneTracker()
        wetlab = tracker.get_status()
        engines = GLOBAL_ENGINE_REGISTRY.list_all_metadata()
        connectors = GLOBAL_CONNECTOR_REGISTRY.list_all_metadata()

        md = [
            "# ACDL Platform Integrity & Environment Audit",
            f"**Audit Timestamp:** `{datetime.now(timezone.utc).isoformat()}`",
            "",
            "## 1. Wet-Lab Acceptance Milestone Status",
            f"> **Status:** **`{wetlab.status.value.upper()}`** (Strictly tracked - Zero fabricated evidence)",
            f"- **Target Entity:** {wetlab.target_entity}",
            f"- **Receptor/Host:** {wetlab.host_or_receptor}",
            f"- **Required Protocol:** {wetlab.required_protocol}",
            "",
            "### Prospective Requirements Checklist:",
        ]
        for req in wetlab.requirements:
            mark = "[x]" if req.satisfied else "[ ]"
            md.append(f"- {mark} **{req.requirement_id}**: {req.description} ({req.evidence_notes})")

        md.extend([
            "",
            "### Active Blockers:",
        ])
        for b in wetlab.blockers:
            md.append(f"- {b}")

        md.extend([
            "",
            "## 2. Computational Engines Registry",
            "| Engine | Display Name | Version | Status | Capabilities | Setup Guidance |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for eng in engines:
            caps = ", ".join(c.value for c in eng.capabilities)
            guidance = eng.setup_guidance or "Ready"
            md.append(f"| `{eng.name}` | {eng.display_name} | {eng.version} | **{eng.status.value}** | {caps} | {guidance} |")

        md.extend([
            "",
            "## 3. Data & Literature Connectors Registry",
            "| Connector | Category | Status | Auth State | Permitted Operations | Citation / Notes |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for con in connectors:
            ops = ", ".join(con.permitted_operations[:3])
            md.append(f"| `{con.name}` | {con.category} | **{con.status.value}** | {con.auth_state} | {ops} | {con.citation or con.setup_guidance or 'N/A'} |")

        return "\n".join(md)
