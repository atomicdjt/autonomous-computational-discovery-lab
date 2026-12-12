import pytest
from acdl.engines.base import EngineStatus
from acdl.engines.unavailable import (
    ORCAAdapter,
    QuantumEspressoAdapter,
    LAMMPSAdapter,
    GROMACSAdapter,
    xTBAdapter,
    SLURMSchedulerAdapter,
    RowanCloudAdapter,
    TamarindBioCloudAdapter,
    ProtoCloudAdapter,
    WolframEngineAdapter,
    AmberMDAdapter,
)


@pytest.mark.parametrize(
    "adapter_cls,expected_name",
    [
        (AmberMDAdapter, "ambermd"),
        (ORCAAdapter, "orca"),
        (QuantumEspressoAdapter, "quantum_espresso"),
        (LAMMPSAdapter, "lammps"),
        (GROMACSAdapter, "gromacs"),
        (xTBAdapter, "xtb"),
        (SLURMSchedulerAdapter, "slurm"),
        (RowanCloudAdapter, "rowan"),
        (TamarindBioCloudAdapter, "tamarind_bio"),
        (ProtoCloudAdapter, "proto"),
        (WolframEngineAdapter, "wolfram"),
    ],
)
def test_unavailable_adapters_status_and_guidance(adapter_cls, expected_name):
    adapter = adapter_cls()
    meta = adapter.discover_status()

    assert meta.name == expected_name
    assert meta.status in {EngineStatus.NOT_INSTALLED, EngineStatus.NOT_CONFIGURED}
    assert len(meta.setup_guidance) > 10
    assert meta.smoke_check_passed is False

    # Smoke check must not crash and must report failure with guidance
    smoke = adapter.run_smoke_check()
    assert smoke.passed is False
    assert len(smoke.message) > 10


def test_input_deck_generation_for_offline_adapters():
    orca = ORCAAdapter()
    deck, sha = orca.generate_input_deck("B3LYP", "def2-SVP", "Opt", "C 0 0 0\nO 0 0 1.2")
    assert "! B3LYP def2-SVP Opt" in deck
    assert len(sha) == 64

    qe = QuantumEspressoAdapter()
    deck, sha = qe.generate_input_deck("test_scf", 40)
    assert "&CONTROL" in deck
    assert len(sha) == 64

    lammps = LAMMPSAdapter()
    deck, sha = lammps.generate_input_deck(3.615)
    assert "lattice fcc 3.615" in deck
    assert len(sha) == 64

    gmx = GROMACSAdapter()
    deck, sha = gmx.generate_input_deck(50000)
    assert "integrator = md" in deck
    assert len(sha) == 64

    xtb = xTBAdapter()
    deck, sha = xtb.generate_input_deck(2)
    assert "gfn=2" in deck
    assert len(sha) == 64

    slurm = SLURMSchedulerAdapter()
    deck, sha = slurm.generate_job_script("test_job", "gpu", "02:00:00", "python run.py")
    assert "#SBATCH --job-name=test_job" in deck
    assert len(sha) == 64

    amber = AmberMDAdapter()
    tleap_deck, tleap_sha = amber.generate_tleap_deck("protein.pdb")
    assert "source leaprc.protein.ff14SB" in tleap_deck
    assert len(tleap_sha) == 64
    sander_min, min_sha = amber.generate_sander_min_deck(300, 150)
    assert "imin=1" in sander_min
    assert len(min_sha) == 64
    sander_md, md_sha = amber.generate_sander_md_deck(10000, 0.002, 310.0)
    assert "temp0=310.0" in sander_md
    assert len(md_sha) == 64
