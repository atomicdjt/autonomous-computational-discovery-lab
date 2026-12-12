import pytest
from acdl.core.evidence import EvidenceState, PropertyCategory
from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput


def test_ase_engine_discovery():
    engine = ASEMaterialsEngine()
    meta = engine.discover_status()
    assert meta.status.value == "available"
    assert "ase" in meta.license.lower() or "lgpl" in meta.license.lower()
    assert len(meta.capabilities) >= 2


def test_cu_fcc_equation_of_state_calculation():
    engine = ASEMaterialsEngine()
    spec = MaterialsEOSInput(
        element="Cu",
        crystal_structure="fcc",
        lattice_constant_guess=3.6,
        strain_range=0.04,
        num_points=7,
    )
    res = engine.calculate_equation_of_state(spec, run_id="test_cu_run")

    assert len(res.volumes) == 7
    assert len(res.energies_ev) == 7

    # Physical known range for EMT FCC Cu:
    # a0 ~ 3.58 - 3.61 A, B0 ~ 130 - 145 GPa
    assert 3.57 <= res.equilibrium_lattice_constant_ang <= 3.63
    assert 120.0 <= res.bulk_modulus_gpa <= 150.0
    assert res.fit_r_squared > 0.999
    assert res.equilibrium_volume_ang3 > 0

    # Checks
    assert len(res.checks) >= 3
    assert all(c.passed for c in res.checks)

    # Property records
    assert len(res.property_records) == 3
    a0_prop = next(p for p in res.property_records if p.name == "equilibrium_lattice_constant")
    assert a0_prop.category == PropertyCategory.LATTICE_PARAMETER
    assert a0_prop.evidence_state == EvidenceState.NUMERICALLY_CHECKED_RESULT
    assert a0_prop.units == "angstrom"

    # Verbatim deck hash
    assert len(res.input_deck_sha256) == 64
    assert "from ase.build import bulk" in res.input_deck_verbatim


def test_ase_unsupported_element_domain_rejection():
    # Attempting to run Fe or C with EMT must fail domain validation
    with pytest.raises(ValueError, match="outside the applicability domain"):
        MaterialsEOSInput(element="Fe", crystal_structure="fcc")

    with pytest.raises(ValueError, match="outside the applicability domain"):
        MaterialsEOSInput(element="C", crystal_structure="fcc")


def test_ase_unsupported_crystal_structure_rejection():
    # Attempting to run BCC with EMT must fail structure validation
    with pytest.raises(ValueError, match="unsupported by ASE EMT"):
        MaterialsEOSInput(element="Cu", crystal_structure="bcc")


def test_ase_smoke_check():
    engine = ASEMaterialsEngine()
    smoke = engine.run_smoke_check()
    assert smoke.passed is True
    assert "reproduced" in smoke.message.lower()
