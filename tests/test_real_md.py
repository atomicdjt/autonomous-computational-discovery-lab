import numpy as np
import openmm as mm
from openmm import app, unit
import pytest

from acdl.engines.openmm_md import MDInput, run_md


@pytest.mark.parametrize("platform", ["Reference", "CPU"])
def test_real_bounded_md_and_compatible_checkpoint(tmp_path, platform):
    result = run_md(MDInput(platform_name=platform, production_steps=100, equilibration_steps=100), tmp_path, "md_test")
    assert result.platform_used == platform
    assert len(result.samples) == 5
    assert result.production_time_ps == .1
    assert all(check.passed for check in result.checks)
    assert np.isfinite(np.asarray(result.frames_angstrom)).all()
    assert (tmp_path / "trajectory.dcd").stat().st_size > 100
    pdb = app.PDBFile(str(tmp_path / "topology.pdb"))
    system = mm.XmlSerializer.deserialize((tmp_path / "system.xml").read_text())
    integrator = mm.XmlSerializer.deserialize((tmp_path / "integrator.xml").read_text())
    properties = {"Threads": "2", "DeterministicForces": "true"} if platform == "CPU" else {}
    replay = app.Simulation(pdb.topology, system, integrator, mm.Platform.getPlatformByName(platform), properties)
    replay.loadCheckpoint(str(tmp_path / "checkpoint.chk"))
    before = replay.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole)
    replay.step(20)
    after = replay.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole)
    assert np.isfinite([before, after]).all()
    assert "not established" in result.diagnostics["equilibration"]


def test_unsupported_ligand_parameterization_blocks_md(tmp_path):
    pdb = "HETATM    1  C1  LIG A   1       0.000   0.000   0.000  1.00  0.00           C  \nEND\n"
    with pytest.raises(ValueError, match="template"):
        run_md(MDInput(pdb_text=pdb, production_steps=20, equilibration_steps=20), tmp_path, "ligand")
    assert not (tmp_path / "trajectory.dcd").exists()


def test_periodic_solvated_md_preparation_and_time_integration(tmp_path):
    result = run_md(MDInput(solvate=True, platform_name="CPU", production_steps=20, equilibration_steps=20), tmp_path, "solvated")
    assert result.particles > 22
    assert result.water_model == "TIP3P-FB"
    assert result.nonbonded_method.startswith("PME")
    assert result.ensemble == "NVT periodic"
    assert all(check.passed for check in result.checks)
