"""Engine adapter registry and runtime capability discovery for ACDL."""

from typing import Dict, List, Optional
from acdl.core.evidence import ValidationCheckResult
from acdl.engines.base import BaseEngineAdapter, EngineMetadata, EngineStatus
from acdl.engines.materials_ase import ASEMaterialsEngine
from acdl.engines.molecular_rdkit import RDKitMolecularEngine
from acdl.engines.molecular_openmm import OpenMMMolecularEngine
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


class EngineRegistry:
    """Central registry for computational engines."""

    def __init__(self):
        self._engines: Dict[str, BaseEngineAdapter] = {}
        self._register_default_engines()

    def _register_default_engines(self) -> None:
        # Real runnable engines
        self.register(ASEMaterialsEngine())
        self.register(RDKitMolecularEngine())
        self.register(OpenMMMolecularEngine())

        # Honest typed unavailable adapters
        self.register(AmberMDAdapter())
        self.register(ORCAAdapter())
        self.register(QuantumEspressoAdapter())
        self.register(LAMMPSAdapter())
        self.register(GROMACSAdapter())
        self.register(xTBAdapter())
        self.register(SLURMSchedulerAdapter())
        self.register(RowanCloudAdapter())
        self.register(TamarindBioCloudAdapter())
        self.register(ProtoCloudAdapter())
        self.register(WolframEngineAdapter())

    def register(self, adapter: BaseEngineAdapter) -> None:
        self._engines[adapter.name] = adapter

    def get(self, name: str) -> BaseEngineAdapter:
        if name not in self._engines:
            raise KeyError(f"Engine '{name}' is not registered. Available engines: {list(self._engines.keys())}")
        return self._engines[name]

    def list_all_metadata(self) -> List[EngineMetadata]:
        return [adapter.discover_status() for adapter in self._engines.values()]

    def list_available(self) -> List[EngineMetadata]:
        return [m for m in self.list_all_metadata() if m.status == EngineStatus.AVAILABLE]

    def list_unavailable(self) -> List[EngineMetadata]:
        return [m for m in self.list_all_metadata() if m.status != EngineStatus.AVAILABLE]

    def run_smoke_checks(self) -> Dict[str, ValidationCheckResult]:
        """Runs smoke checks across all available engines."""
        results: Dict[str, ValidationCheckResult] = {}
        for name, adapter in self._engines.items():
            results[name] = adapter.run_smoke_check()
        return results


# Global singleton registry
GLOBAL_ENGINE_REGISTRY = EngineRegistry()
