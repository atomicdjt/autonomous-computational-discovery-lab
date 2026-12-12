"""Checks must cover the actual method and observable being published."""
import pytest

from acdl import worker
from acdl.core.evidence import ScientificIntegrityError
from acdl.domain import JobRequest, MethodKind
from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput
from acdl.reporting.generator import EvidenceReportGenerator as Reports
from acdl.service import ExecutionService


@pytest.fixture
def copper():
    return ASEMaterialsEngine().calculate_equation_of_state(MaterialsEOSInput(), "cu")


@pytest.mark.parametrize("render", [Reports.generate_campaign_json_report,
                                   Reports.generate_campaign_markdown_report])
@pytest.mark.parametrize("defect", ["omitted", "duplicate", "wrong_method", "unknown_observable"])
def test_report_rejects_matching_but_insufficient_evidence(tmp_path, copper, render, defect):
    kind = MethodKind.MATERIALS
    checks = copper.checks.copy()
    name = copper.property_records[0].name
    if defect == "omitted":
        checks.pop()
        message = "birch_murnaghan_fit_r2"
    elif defect == "duplicate":
        checks.append(checks[0])
        message = "duplicate diagnostic"
    elif defect == "wrong_method":
        kind = MethodKind.OPENMM_MINIMIZE
        message = "no diagnostic policy"
    else:
        name = "experimental_lattice_constant"
        message = "no diagnostic policy"
    prop = copper.property_records[0].model_copy(update={"checks": checks, "name": name})
    request = JobRequest(campaign_id="copper", kind=kind, parameters={})
    plan = ExecutionService(tmp_path).plan(request, "cu")
    args = dict(campaign_id="copper", title="FCC Cu", question=plan.question, properties=[prop],
                execution_plan=plan, provenance={}, checks=checks)
    if render == Reports.generate_campaign_markdown_report:
        args["scientific_rationale"] = plan.scientific_rationale
    with pytest.raises(ScientificIntegrityError, match=message):
        render(**args)


@pytest.mark.parametrize("kind, target", [
    (MethodKind.MATERIALS, "top_level"),
    (MethodKind.ADAPTIVE_EOS, "archived_iteration"),
])
def test_service_refuses_incomplete_diagnostics(tmp_path, monkeypatch, kind, target):
    service = ExecutionService(tmp_path)
    request = JobRequest(campaign_id="copper", kind=kind, parameters={})
    job = service.submit(request)
    calculate = ASEMaterialsEngine.calculate_equation_of_state

    def omit_check(engine, spec, run_id):
        result = calculate(engine, spec, run_id)
        if target == "top_level" or run_id.endswith("_iteration_0"):
            result.checks.pop()
            for prop in result.property_records:
                prop.checks = result.checks.copy()
        return result

    def run_fixture(job_id, owner, request, directory, pid, started):
        worker.execute(request, directory, job_id)

    monkeypatch.setattr(ASEMaterialsEngine, "calculate_equation_of_state", omit_check)
    monkeypatch.setattr(service, "_process", run_fixture)
    result = service.run(job["id"])
    assert result["state"] == "failed"
    assert result["error"]["type"] == "ScientificIntegrityError"
    assert "birch_murnaghan_fit_r2" in result["error"]["message"]
    assert result["outcome"] is None
    assert list(service.data_dir.glob("runs/*/compute_*/compute_complete.json"))
    assert not list((tmp_path / "bundles").glob("*.zip"))
