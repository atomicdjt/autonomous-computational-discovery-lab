"""Local calculation claims must agree with their run before publication."""
import json

import pytest

from acdl import worker
from acdl.core.evidence import EvidenceState, ScientificIntegrityError, ScientificPropertyRecord
from acdl.domain import JobRequest, MethodKind
from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput
from acdl.reporting.generator import EvidenceReportGenerator
from acdl.service import ExecutionService


@pytest.fixture(scope="module")
def copper():
    return ASEMaterialsEngine().calculate_equation_of_state(MaterialsEOSInput(), "cu")


def report(tmp_path, prop, checks, fmt):
    request = JobRequest(campaign_id="copper", kind=MethodKind.MATERIALS, parameters={})
    plan = ExecutionService(tmp_path).plan(request, "cu")
    args = dict(campaign_id="copper", title="FCC Cu", question=plan.question, properties=[prop],
                execution_plan=plan, provenance={}, checks=checks)
    if fmt == "md":
        return EvidenceReportGenerator.generate_campaign_markdown_report(
            **args, scientific_rationale=plan.scientific_rationale)
    return EvidenceReportGenerator.generate_campaign_json_report(**args)


def test_checked_copper_keeps_model_context(tmp_path, copper):
    prop = copper.property_records[0]
    md = report(tmp_path, prop, copper.checks, "md")
    assert prop.evidence_state == EvidenceState.NUMERICALLY_CHECKED_RESULT
    for text in (str(prop.value), "angstrom", prop.method, prop.evidence_state.badge,
                 prop.validation_scope, "Unquantified"):
        assert text in md
    data = json.loads(report(tmp_path, prop, copper.checks, "json"))
    assert data["properties"] == [prop.model_dump(mode="json")]
    assert data["properties"][0]["conditions"]["temperature_k"] == 0


@pytest.mark.parametrize("fmt", ["md", "json"])
@pytest.mark.parametrize("case", ["missing", "failed", "changed", "imported", "benchmark", "classification", "experimental"])
def test_campaign_refuses_unsupported_claim(tmp_path, copper, fmt, case):
    fields = copper.property_records[0].model_dump(mode="json")
    checks = [check.model_copy() for check in copper.checks]
    if case == "missing":
        checks.clear()
    elif case == "failed":
        checks[-1].passed = False
    elif case == "changed":
        checks[-1].threshold = "different threshold"
    elif case == "imported":
        fields["origin"] = "IMPORTED_EXTERNAL_DATA"
    elif case == "experimental":
        fields.update(evidence_state="experimentally_corroborated", independent_review_id="unlinked")
    else:
        fields.update(benchmark_protocol_id="unlinked", source_ids=["unlinked"])
        if case == "benchmark":
            fields["evidence_state"] = "benchmark_qualified"
        else:
            fields["claim_classification"] = "VALIDATED_BENCHMARK_COMPARISON"
    # Historical payloads remain readable. Publication must check their support.
    prop = ScientificPropertyRecord.model_validate(fields)
    with pytest.raises(ScientificIntegrityError, match=prop.name):
        report(tmp_path, prop, checks, fmt)


def test_service_rejects_inconsistent_worker_before_export(tmp_path, monkeypatch):
    service = ExecutionService(tmp_path)
    request = JobRequest(campaign_id="cu", kind=MethodKind.MATERIALS, parameters={})
    job = service.submit(request)
    calculate = ASEMaterialsEngine.calculate_equation_of_state

    def inconsistent_result(*args):
        result = calculate(*args)
        # Keep all property checks but omit one run check before the worker hashes it.
        return result.model_copy(update={"checks": result.checks[:-1]})

    def in_process(job_id, owner, request, directory, pid, started):
        worker.execute(request, directory, job_id)

    monkeypatch.setattr(ASEMaterialsEngine, "calculate_equation_of_state", inconsistent_result)
    monkeypatch.setattr(service, "_process", in_process)
    result = service.run(job["id"])
    assert result["state"] == "failed"
    assert result["error"]["type"] == "ScientificIntegrityError"
    assert result["outcome"] is None
    assert not list((tmp_path / "bundles").glob("*.zip"))
    assert list(service.data_dir.glob("runs/*/compute_*/compute_complete.json"))
