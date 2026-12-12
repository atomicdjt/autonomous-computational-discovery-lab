"""Computational engines and adapters for ACDL."""

from acdl.engines.base import BaseEngineAdapter, EngineCapability, EngineMetadata, EngineStatus
from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput, MaterialsEOSResult
from acdl.engines.molecular_rdkit import RDKitMolecularEngine, MolecularInput, MolecularResult
from acdl.engines.molecular_openmm import OpenMMMolecularEngine, OpenMMInput, OpenMMResult
from acdl.engines.registry import EngineRegistry, GLOBAL_ENGINE_REGISTRY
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
)

__all__ = [
    "BaseEngineAdapter",
    "EngineCapability",
    "EngineMetadata",
    "EngineStatus",
    "ASEMaterialsEngine",
    "MaterialsEOSInput",
    "MaterialsEOSResult",
    "RDKitMolecularEngine",
    "MolecularInput",
    "MolecularResult",
    "OpenMMMolecularEngine",
    "OpenMMInput",
    "OpenMMResult",
    "EngineRegistry",
    "GLOBAL_ENGINE_REGISTRY",
    "ORCAAdapter",
    "QuantumEspressoAdapter",
    "LAMMPSAdapter",
    "GROMACSAdapter",
    "xTBAdapter",
    "SLURMSchedulerAdapter",
    "RowanCloudAdapter",
    "TamarindBioCloudAdapter",
    "ProtoCloudAdapter",
    "WolframEngineAdapter",
]
