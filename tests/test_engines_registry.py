import pytest
from acdl.engines.base import EngineStatus
from acdl.engines.registry import GLOBAL_ENGINE_REGISTRY, EngineRegistry


def test_registry_contains_real_and_unavailable_engines():
    registry = GLOBAL_ENGINE_REGISTRY
    available = registry.list_available()
    unavailable = registry.list_unavailable()

    available_names = {m.name for m in available}
    unavailable_names = {m.name for m in unavailable}

    # Verify real engines are available
    assert "ase_emt" in available_names
    assert "rdkit_mmff94" in available_names
    assert "openmm" in available_names

    # Verify unavailable adapters are present
    assert "ambermd" in unavailable_names
    assert "orca" in unavailable_names
    assert "quantum_espresso" in unavailable_names
    assert "lammps" in unavailable_names
    assert "gromacs" in unavailable_names
    assert "xtb" in unavailable_names
    assert "slurm" in unavailable_names
    assert "rowan" in unavailable_names
    assert "tamarind_bio" in unavailable_names
    assert "proto" in unavailable_names
    assert "wolfram" in unavailable_names


def test_registry_get_and_missing():
    registry = EngineRegistry()
    ase = registry.get("ase_emt")
    assert ase.name == "ase_emt"

    with pytest.raises(KeyError, match="not registered"):
        registry.get("non_existent_engine")


def test_registry_smoke_checks():
    registry = GLOBAL_ENGINE_REGISTRY
    smoke_results = registry.run_smoke_checks()

    # Real engines must pass smoke checks
    assert smoke_results["ase_emt"].passed is True
    assert smoke_results["rdkit_mmff94"].passed is True
    assert smoke_results["openmm"].passed is True

    # Unavailable engines must fail gracefully
    assert smoke_results["orca"].passed is False
    assert "not_installed" in smoke_results["orca"].message.lower() or "unavailable" in smoke_results["orca"].message.lower()
