import pytest
from acdl.engines.molecular_openmm import OpenMMInput, OpenMMMolecularEngine


def test_openmm_engine_discovery():
    engine = OpenMMMolecularEngine()
    meta = engine.discover_status()
    assert meta.status.value == "available"
    assert "openmm" in meta.name
    assert "Reference" in meta.setup_guidance or "CPU" in meta.setup_guidance


def test_openmm_alanine_dipeptide_minimization():
    engine = OpenMMMolecularEngine()
    spec = OpenMMInput(
        platform_name="Reference",
        max_minimization_steps=100,
    )
    res = engine.minimize_system(spec, run_id="test_openmm_ala")

    assert res.num_particles == 22
    assert res.minimized_energy_kj_mol < res.initial_energy_kj_mol
    assert len(res.checks) == 3
    assert all(c.passed for c in res.checks[:2])
    assert res.converged == (res.rms_force_kj_mol_nm <= spec.tolerance_kj_mol_nm)
    assert len(res.input_deck_sha256) == 64


def test_openmm_smoke_check():
    engine = OpenMMMolecularEngine()
    smoke = engine.run_smoke_check()
    assert smoke.passed is True
