"""Prevent source misattribution, evidence inflation and nonphysical conversions."""
import math

import pytest
from pydantic import ValidationError

from acdl.core.evidence import (
    ClaimClassification, ConditionsRecord, EvidenceOrigin, EvidenceState,
    PropertyCategory, ScientificIntegrityError, ScientificPropertyRecord,
    compute_ki_from_ic50, compute_pkd_from_kd,
    compute_standard_binding_free_energy, compute_kd_from_standard_binding_free_energy,
)
from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput
from acdl.engines.molecular_rdkit import MolecularInput, RDKitMolecularEngine


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf"), -float("inf")])
def test_nonphysical_thermodynamic_inputs_rejected(value):
    with pytest.raises(ScientificIntegrityError):
        compute_pkd_from_kd(value)
    with pytest.raises(ScientificIntegrityError):
        compute_standard_binding_free_energy(value)
    with pytest.raises(ScientificIntegrityError):
        compute_standard_binding_free_energy(1e-9, temperature_k=value)


@pytest.mark.parametrize("dg", [-1e6, 1e6, float("nan"), float("inf")])
def test_kd_unrepresentable_values_rejected(dg):
    with pytest.raises(ScientificIntegrityError):
        compute_kd_from_standard_binding_free_energy(dg)


def test_dimensionless_standard_state_and_ki_assumptions():
    dg, _ = compute_standard_binding_free_energy(1e-9, standard_concentration_molar=0.1)
    assert math.isclose(compute_kd_from_standard_binding_free_energy(dg, standard_concentration_molar=0.1), 1e-9, rel_tol=1e-14)
    with pytest.raises(ScientificIntegrityError, match="assumptions"):
        compute_ki_from_ic50(1e-8, 1e-5, 1e-5)
    assert compute_ki_from_ic50(1e-8, 1e-5, 1e-5, competitive_equilibrium_assumptions_satisfied=True) == 5e-9


def test_imported_literature_cannot_become_an_independent_benchmark():
    with pytest.raises(ScientificIntegrityError, match="benchmark qualification"):
        ScientificPropertyRecord(property_id="bad", name="delta_g", entity_id="complex", entity_name="Complex",
            entity_type="complex", category=PropertyCategory.ABSOLUTE_BINDING_FREE_ENERGY,
            value=-13.8, units="kcal/mol", method="Imported paper", evidence_state=EvidenceState.BENCHMARK_QUALIFIED,
            origin=EvidenceOrigin.IMPORTED_LITERATURE_RESULT, provenance_id="source", source_ids=["paper"])


def test_unknown_conditions_are_not_invented():
    conditions = ConditionsRecord()
    assert conditions.temperature_k is conditions.ph is conditions.solvent is conditions.ionic_strength_molar is None


def test_all_property_categories_round_trip():
    for category in PropertyCategory:
        units = "M^-1" if category == PropertyCategory.EXPERIMENTAL_ASSOCIATION_KA else "M" if category in {
            PropertyCategory.EXPERIMENTAL_AFFINITY_KD, PropertyCategory.EXPERIMENTAL_AFFINITY_KI, PropertyCategory.EXPERIMENTAL_ASSAY_IC50
        } else "unspecified"
        p = ScientificPropertyRecord(property_id="roundtrip", name=category.value, entity_id="entity", entity_name="Entity",
            entity_type="test", category=category, value=1, units=units, method="Fixture",
            evidence_state=EvidenceState.IMPORTED_OBSERVATION, provenance_id="fixture",
            metadata={"nested": {"values": [1, True, None]}}, claim_classification=ClaimClassification.UNVERIFIED_OR_INCONCLUSIVE)
        assert ScientificPropertyRecord.model_validate_json(p.model_dump_json()) == p


def test_eos_errors_are_not_fabricated():
    result = ASEMaterialsEngine().calculate_equation_of_state(MaterialsEOSInput(), "integrity_eos")
    assert all(p.uncertainty.value is None for p in result.property_records)
    assert result.fit_diagnostics["eos_form_b0_spread_gpa"] >= 0
    assert len(result.fit_diagnostics["residuals_ev"]) == len(result.volumes)


@pytest.mark.parametrize("lattice,strain", [(0, .05), (-3, .05), (float("nan"), .05), (3.6, 0), (3.6, 1)])
def test_eos_sampling_limits(lattice, strain):
    with pytest.raises(ValidationError):
        MaterialsEOSInput(lattice_constant_guess=lattice, strain_range=strain)


def test_missing_mmff_is_not_silently_replaced_by_uff():
    result = RDKitMolecularEngine().optimize_and_characterize(MolecularInput(smiles="N.N.Cl[Pt]Cl", num_conformers=1), "unsupported")
    assert result.force_field is None
    assert result.lowest_energy_kcal is None
    assert result.conformer_energies_kcal == []
    assert not result.checks[0].passed
    assert all(p.category != PropertyCategory.CONFORMATIONAL_STRAIN for p in result.property_records)


def test_single_atomic_ion_has_no_false_conformer_or_druglikeness_claim():
    result = RDKitMolecularEngine().optimize_and_characterize(MolecularInput(smiles="[Na+]", num_conformers=2), "sodium")
    assert result.force_field is None
    assert result.lowest_energy_kcal is None
    assert result.logp is None and result.qed_score is None
    assert result.property_records == []
    assert not result.checks[0].passed
    assert "no molecular conformer" in result.identity_diagnostics["applicability"]
