import pytest
from acdl.benchmarks.mdforge_cb7 import MDForgeBromantaneCB7Benchmark
from acdl.benchmarks.wetlab_tracker import MilestoneStatus, WetLabMilestoneTracker
from acdl.core.evidence import EvidenceState


def test_mdforge_bromantane_cb7_benchmark():
    bm = MDForgeBromantaneCB7Benchmark()
    res = bm.run_benchmark_audit("bm_test_01")

    assert res.host_name == "Cucurbit[7]uril (CB[7])"
    assert res.guest_name == "Bromantane"
    assert res.experimental_ka_molar_inv == 8e12
    assert res.source_reported_delta_g_kcal_mol == -17.6
    assert res.computed_delta_g_kcal_mol is None
    assert res.within_chemical_accuracy is None
    assert res.task_classification.value == "IMPORTED_LITERATURE_RESULT"
    assert res.evidence_state == EvidenceState.IMPORTED_OBSERVATION
    assert res.acdl_executed_binding_free_energy is False
    assert len(res.limitations) >= 3
    assert len(res.property_records) == 2


def test_wetlab_milestone_tracker_strictly_pending():
    tracker = WetLabMilestoneTracker()
    rec = tracker.get_status()

    # Milestone MUST be PENDING - no fake validations
    assert rec.status == MilestoneStatus.PENDING
    assert len(rec.requirements) >= 4
    assert not any(r.satisfied for r in rec.requirements)
    assert len(rec.blockers) >= 2

    # Attempt to claim 'confirmed' without fulfilling requirements must be rejected
    ok, msg = tracker.audit_claim("confirmed")
    assert ok is False
    assert "PENDING" in msg


def test_wetlab_ingest_retrospective_literature_remains_pending():
    tracker = WetLabMilestoneTracker()
    status, notes = tracker.ingest_experimental_data(
        entity_name="Bromantane",
        host_or_target="Cucurbit[7]uril (CB[7])",
        property_name="binding_free_energy",
        measured_value=-13.1,
        units="kcal/mol",
        replicates_count=3,
        controls_passed=True,
        protocol_description="Competition 1H NMR",
        raw_data_sha256="abcdef0123456789abcdef0123456789",
        is_retrospective_literature=True,  # Retrospective!
    )
    assert status == MilestoneStatus.PENDING
    assert any("retrospective" in n.lower() for n in notes)


def test_wetlab_ingest_valid_prospective_requires_independent_review():
    tracker = WetLabMilestoneTracker()
    status, notes = tracker.ingest_experimental_data(
        entity_name="Bromantane",
        host_or_target="Cucurbit[7]uril (CB[7])",
        property_name="binding_free_energy",
        measured_value=-13.1,
        units="kcal/mol",
        replicates_count=4,
        controls_passed=True,
        protocol_description="Blinded Prospective NMR Titration",
        raw_data_sha256="1234567890abcdef" * 4,
        prospective_prediction_hash="fedcba0987654321" * 4,
        is_retrospective_literature=False,
    )
    assert status == MilestoneStatus.PENDING
    assert any("SUBMITTED_FOR_REVIEW" in n for n in notes)
    assert tracker.get_status().submission_status == MilestoneStatus.SUBMITTED_FOR_REVIEW
    assert tracker.get_status().status == MilestoneStatus.PENDING
