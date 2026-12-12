import pytest
from acdl.core.evidence import EvidenceState, PropertyCategory
from acdl.engines.molecular_rdkit import MolecularInput, RDKitMolecularEngine


def test_rdkit_engine_discovery():
    engine = RDKitMolecularEngine()
    meta = engine.discover_status()
    assert meta.status.value == "available"
    assert "rdkit" in meta.name
    assert len(meta.capabilities) >= 3


def test_aspirin_optimization_and_descriptors():
    engine = RDKitMolecularEngine()
    spec = MolecularInput(
        smiles="CC(=O)Oc1ccccc1C(=O)O",
        name="Aspirin",
        num_conformers=3,
        random_seed=42,
    )
    res = engine.optimize_and_characterize(spec, run_id="test_aspirin")

    assert res.canonical_smiles == "CC(=O)Oc1ccccc1C(=O)O"
    assert res.formula == "C9H8O4"
    assert 179.0 <= res.molecular_weight <= 181.0
    assert 1.0 <= res.logp <= 1.5
    assert res.steric_clash_count == 0
    assert res.lowest_energy_kcal > 0
    assert 1 <= len(res.conformer_energies_kcal) <= 3

    # Check that checks passed
    assert len(res.checks) == 3
    assert all(c.passed for c in res.checks)

    # Property records distinction
    energy_prop = next(p for p in res.property_records if p.name == "lowest_optimized_mmff94_potential_energy")
    assert energy_prop.category == PropertyCategory.MOLECULAR_MECHANICS_ENERGY
    assert energy_prop.evidence_state == EvidenceState.NUMERICALLY_CHECKED_RESULT
    assert "not strain" in energy_prop.metadata["interpretation"]

    logp_prop = next(p for p in res.property_records if p.name == "calculated_logp")
    assert logp_prop.category == PropertyCategory.CHEMINFORMATIC_DESCRIPTOR
    assert logp_prop.evidence_state == EvidenceState.MODEL_PREDICTION

    # Deck hash
    assert len(res.input_deck_sha256) == 64


def test_rdkit_invalid_smiles_handling():
    engine = RDKitMolecularEngine()
    spec = MolecularInput(smiles="INVALID_SMILES_STRING_123", name="Bad")
    with pytest.raises(ValueError, match="Invalid SMILES"):
        engine.optimize_and_characterize(spec, run_id="bad_smiles")


def test_rdkit_smoke_check():
    engine = RDKitMolecularEngine()
    smoke = engine.run_smoke_check()
    assert smoke.passed is True
