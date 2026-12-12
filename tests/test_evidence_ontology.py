import pytest
import math
from acdl.core.evidence import (
    EvidenceState,
    PropertyCategory,
    ScientificPropertyRecord,
    ScientificIntegrityError,
    ValidationCheckResult,
    compute_pkd_from_kd,
    check_ic50_to_kd_guard,
)


def test_seven_evidence_states_defined():
    expected_states = {
        "imported_observation",
        "model_prediction",
        "computed_result",
        "numerically_checked_result",
        "benchmark_qualified",
        "experimentally_corroborated",
        "unresolved_failed_inconclusive",
    }
    actual_states = {s.value for s in EvidenceState}
    assert actual_states == expected_states
    for s in EvidenceState:
        assert s.badge.startswith("[") and s.badge.endswith("]")
        assert len(s.plain_language_description) > 20


def test_docking_score_cannot_be_experimentally_corroborated():
    with pytest.raises(ScientificIntegrityError, match="Integrity Violation"):
        ScientificPropertyRecord(
            property_id="test_docking_01",
            name="docking_glide_score",
            entity_id="ligand_01",
            entity_name="TestLigand",
            entity_type="molecule",
            category=PropertyCategory.DOCKING_SCORE,
            value=-8.5,
            units="kcal/mol",
            method="Glide XP",
            evidence_state=EvidenceState.EXPERIMENTALLY_CORROBORATED,
            provenance_id="prov_01",
        )


def test_experimental_affinity_cannot_be_purely_computed():
    with pytest.raises(ScientificIntegrityError, match="Integrity Violation"):
        ScientificPropertyRecord(
            property_id="test_kd_01",
            name="dissociation_constant_kd",
            entity_id="ligand_01",
            entity_name="TestLigand",
            entity_type="molecule",
            category=PropertyCategory.EXPERIMENTAL_AFFINITY_KD,
            value=1.5e-8,
            units="molar",
            method="Simulation MD",
            evidence_state=EvidenceState.COMPUTED_RESULT,
            provenance_id="prov_01",
        )


def test_numerically_checked_requires_passed_checks():
    # Failing check
    with pytest.raises(ScientificIntegrityError, match="Integrity Violation"):
        ScientificPropertyRecord(
            property_id="test_check_01",
            name="bulk_modulus",
            entity_id="cu_fcc",
            entity_name="Cu",
            entity_type="crystal",
            category=PropertyCategory.BULK_MODULUS,
            value=133.0,
            units="GPa",
            method="ASE-EMT",
            evidence_state=EvidenceState.NUMERICALLY_CHECKED_RESULT,
            provenance_id="prov_01",
            checks=[
                ValidationCheckResult(
                    check_name="mechanical_stability",
                    passed=False,
                    scope="stability",
                    message="Failed"
                )
            ],
        )


def test_pkd_calculation():
    kd = 1.0e-9  # 1 nM
    pkd = compute_pkd_from_kd(kd)
    assert math.isclose(pkd, 9.0, abs_tol=1e-5)

    with pytest.raises(ScientificIntegrityError):
        compute_pkd_from_kd(-1.0)


def test_ic50_to_kd_cheng_prusoff_guard():
    # Missing Km or substrate must raise error
    with pytest.raises(ScientificIntegrityError, match="Cheng-Prusoff"):
        check_ic50_to_kd_guard(ic50_molar=1.0e-8)

    # Valid Cheng-Prusoff conversion: Ki = IC50 / (1 + [S]/Km)
    # [S] = 10 uM, Km = 10 uM -> Ki = IC50 / 2
    ki = check_ic50_to_kd_guard(ic50_molar=10.0e-9, substrate_molar=10.0e-6, km_molar=10.0e-6, competitive_equilibrium_assumptions_satisfied=True)
    assert math.isclose(ki, 5.0e-9, rel_tol=1e-5)


def test_standard_binding_free_energy_calculation():
    from acdl.core.evidence import (
        compute_standard_binding_free_energy,
        compute_kd_from_standard_binding_free_energy,
    )

    # For Kd = 1 nM at 298.15 K:
    # Delta G^0 = R * T * ln(1e-9) ~ 0.592485 * (-20.723) ~ -12.28 kcal/mol
    dg, stmt = compute_standard_binding_free_energy(1.0e-9, temperature_k=298.15)
    assert math.isclose(dg, -12.279, abs_tol=0.01)
    assert "Standard state" in stmt
    assert "Delta G < 0" in stmt

    # Round trip
    kd_back = compute_kd_from_standard_binding_free_energy(dg, temperature_k=298.15)
    assert math.isclose(kd_back, 1.0e-9, rel_tol=1e-3)

    # Guard on non-positive Kd
    with pytest.raises(ScientificIntegrityError):
        compute_standard_binding_free_energy(-1.0e-9)
