"""OpenMM Molecular Mechanics Engine (CPU/Reference Platform).

Section 11.3: Real runnable simulation engine.
Performs classical molecular mechanics energy minimization and dynamics with
OpenMM on CPU/Reference platforms using validated force fields (Amber14).
"""

import io
import math
import numpy as np
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

import openmm as mm
from openmm import app, unit

from acdl.core.evidence import (
    ClaimClassification,
    ConditionsRecord,
    EvidenceOrigin,
    EvidenceState,
    PropertyCategory,
    ScientificPropertyRecord,
    UncertaintyRecord,
    UncertaintyType,
    ValidationCheckResult,
)
from acdl.core.provenance import hash_content_sha256
from acdl.engines.base import BaseEngineAdapter, EngineCapability, EngineMetadata, EngineStatus


# Alanine dipeptide PDB fixture; keep ATOM records padded to 80 columns.
ALANINE_DIPEPTIDE_PDB = """ATOM      1  CH3 ACE A   1       2.000   1.000   0.000  1.00  0.00           C  
ATOM      2  H1  ACE A   1       2.000   2.000   0.000  1.00  0.00           H  
ATOM      3  H2  ACE A   1       2.866   0.667   0.500  1.00  0.00           H  
ATOM      4  H3  ACE A   1       2.000   0.667  -1.000  1.00  0.00           H  
ATOM      5  C   ACE A   1       0.750   0.400   0.600  1.00  0.00           C  
ATOM      6  O   ACE A   1       0.750  -0.800   0.800  1.00  0.00           O  
ATOM      7  N   ALA A   2      -0.350   1.150   0.800  1.00  0.00           N  
ATOM      8  H   ALA A   2      -0.350   2.150   0.600  1.00  0.00           H  
ATOM      9  CA  ALA A   2      -1.600   0.600   1.300  1.00  0.00           C  
ATOM     10  HA  ALA A   2      -1.600  -0.400   0.900  1.00  0.00           H  
ATOM     11  CB  ALA A   2      -1.600   0.600   2.800  1.00  0.00           C  
ATOM     12  HB1 ALA A   2      -1.600   1.600   3.200  1.00  0.00           H  
ATOM     13  HB2 ALA A   2      -2.500   0.100   3.100  1.00  0.00           H  
ATOM     14  HB3 ALA A   2      -0.700   0.100   3.100  1.00  0.00           H  
ATOM     15  C   ALA A   2      -2.800   1.300   0.700  1.00  0.00           C  
ATOM     16  O   ALA A   2      -2.800   2.500   0.500  1.00  0.00           O  
ATOM     17  N   NME A   3      -3.850   0.550   0.450  1.00  0.00           N  
ATOM     18  H   NME A   3      -3.850  -0.450   0.650  1.00  0.00           H  
ATOM     19  CH3 NME A   3      -5.050   1.150  -0.100  1.00  0.00           C  
ATOM     20  H1  NME A   3      -5.900   0.500   0.100  1.00  0.00           H  
ATOM     21  H2  NME A   3      -5.000   1.250  -1.180  1.00  0.00           H  
ATOM     22  H3  NME A   3      -5.150   2.130   0.350  1.00  0.00           H  
TER      23      NME A   3
END
"""


class OpenMMInput(BaseModel):
    pdb_text: str = Field(default=ALANINE_DIPEPTIDE_PDB, min_length=1, max_length=1_000_000, description="PDB format structure text")
    system_name: str = Field(default="AlanineDipeptide", description="Name of molecular system")
    forcefield_file: str = Field(default="amber14-all.xml", pattern=r"^amber14-all\.xml$", description="Allowlisted bundled Amber14 forcefield")
    platform_name: str = Field(default="CPU", pattern=r"^(CPU|Reference|OpenCL)$", description="Preferred platform: CPU, Reference, OpenCL")
    max_minimization_steps: int = Field(default=200, ge=10, le=5000)
    tolerance_kj_mol_nm: float = Field(default=10.0, ge=0.1, le=100.0)


class OpenMMResult(BaseModel):
    system_name: str
    platform_used: str
    num_particles: int
    initial_energy_kj_mol: float
    minimized_energy_kj_mol: float
    converged: bool
    rms_force_kj_mol_nm: Optional[float] = None
    input_deck_verbatim: str
    input_deck_sha256: str
    checks: List[ValidationCheckResult] = Field(default_factory=list)
    property_records: List[ScientificPropertyRecord] = Field(default_factory=list)


class OpenMMMolecularEngine(BaseEngineAdapter):
    """Real runnable molecular mechanics engine using OpenMM."""

    def __init__(self):
        super().__init__(
            name="openmm",
            display_name="OpenMM Molecular Dynamics Engine",
            license_info="MIT / LGPL-3.0",
        )

    def discover_status(self) -> EngineMetadata:
        try:
            import openmm
            available_platforms = [
                openmm.Platform.getPlatform(i).getName()
                for i in range(openmm.Platform.getNumPlatforms())
            ]
            return EngineMetadata(
                name=self.name,
                display_name=self.display_name,
                version=openmm.__version__,
                status=EngineStatus.AVAILABLE,
                capabilities=[
                    EngineCapability.MOLECULAR_MECHANICS,
                    EngineCapability.MOLECULAR_DYNAMICS,
                ],
                license=self.license_info,
                missing_prerequisites=[],
                setup_guidance=f"OpenMM is available. Detected platforms: {available_platforms}",
                smoke_check_passed=False,
                smoke_check_details="Package/platform discovery only; actual context creation and calculation must be tested",
            )
        except ImportError:
            return EngineMetadata(
                name=self.name,
                display_name=self.display_name,
                version="unknown",
                status=EngineStatus.NOT_INSTALLED,
                capabilities=[],
                license=self.license_info,
                missing_prerequisites=["openmm"],
                setup_guidance="Install openmm with: uv pip install openmm",
                smoke_check_passed=False,
            )

    def run_smoke_check(self) -> ValidationCheckResult:
        """Executes alanine dipeptide energy minimization on CPU/Reference."""
        try:
            res = self.minimize_system(
                OpenMMInput(platform_name="Reference", max_minimization_steps=100),
                run_id="smoke_check"
            )
            passed = math.isfinite(res.minimized_energy_kj_mol) and (res.minimized_energy_kj_mol < res.initial_energy_kj_mol)
            return ValidationCheckResult(
                check_name="openmm_minimization_smoke_check",
                passed=passed,
                threshold="E_min < E_init and finite energy",
                observed_value=f"E_init={res.initial_energy_kj_mol:.1f}, E_min={res.minimized_energy_kj_mol:.1f} kJ/mol on {res.platform_used}",
                scope="OpenMM Alanine Dipeptide minimization benchmark",
                message="OpenMM smoke test succeeded." if passed else "OpenMM smoke test failed energy minimization check.",
            )
        except Exception as e:
            return ValidationCheckResult(
                check_name="openmm_minimization_smoke_check",
                passed=False,
                scope="OpenMM Alanine Dipeptide minimization benchmark",
                message=f"Smoke check exception: {str(e)}",
            )

    def minimize_system(self, spec: OpenMMInput, run_id: str) -> OpenMMResult:
        """Minimizes potential energy of a PDB system with OpenMM."""
        verbatim_deck = (
            f"# OpenMM Molecular Mechanics Energy Minimization\n"
            f"# System: {spec.system_name}\n"
            f"# Forcefield: {spec.forcefield_file}\n"
            f"# Platform: {spec.platform_name}\n"
            f"# MaxSteps: {spec.max_minimization_steps}, Tolerance: {spec.tolerance_kj_mol_nm} kJ/(mol nm)\n"
            f"import openmm as mm\n"
            f"from openmm import app, unit\n"
            f"from acdl.engines.molecular_openmm import OpenMMInput, OpenMMMolecularEngine\n"
            f"spec = OpenMMInput.model_validate({spec.model_dump()!r})\n"
            f"result = OpenMMMolecularEngine().minimize_system(spec, run_id='typed_replay')\n"
            f"print(result.model_dump_json())\n"
        )
        deck_hash = hash_content_sha256(verbatim_deck)

        if not spec.pdb_text or not spec.pdb_text.strip():
            raise ValueError("Input PDB text is empty.")
        if "ATOM" not in spec.pdb_text and "HETATM" not in spec.pdb_text:
            raise ValueError(f"Input PDB text for system '{spec.system_name}' contains no valid ATOM or HETATM records.")

        pdb_file = io.StringIO(spec.pdb_text)
        try:
            pdb = app.PDBFile(pdb_file)
        except Exception as e:
            raise ValueError(f"OpenMM failed to parse PDB structure for '{spec.system_name}': {str(e)}")

        ff = app.ForceField(spec.forcefield_file)
        system = ff.createSystem(
            pdb.topology,
            nonbondedMethod=app.NoCutoff,
            constraints=None,
        )

        integrator = mm.VerletIntegrator(0.001 * unit.picoseconds)

        # Select platform with fallback
        try:
            platform = mm.Platform.getPlatformByName(spec.platform_name)
        except Exception:
            # Fallback to CPU, then Reference
            try:
                platform = mm.Platform.getPlatformByName("CPU")
            except Exception:
                platform = mm.Platform.getPlatformByName("Reference")

        properties = {"Threads": "2"} if platform.getName() == "CPU" else {}
        simulation = app.Simulation(pdb.topology, system, integrator, platform, properties)
        simulation.context.setPositions(pdb.positions)

        # Initial state energy
        state_init = simulation.context.getState(getEnergy=True)
        e_init_kj = float(state_init.getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole))

        # Perform minimization
        simulation.minimizeEnergy(
            tolerance=spec.tolerance_kj_mol_nm * unit.kilojoules_per_mole / unit.nanometer,
            maxIterations=spec.max_minimization_steps,
        )

        # Final state energy
        state_final = simulation.context.getState(getEnergy=True, getForces=True)
        e_final_kj = float(state_final.getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole))

        forces = np.asarray(state_final.getForces(asNumpy=True).value_in_unit(unit.kilojoules_per_mole / unit.nanometer))
        finite = math.isfinite(e_init_kj) and math.isfinite(e_final_kj) and bool(np.isfinite(forces).all())
        rms_force = float(np.sqrt(np.mean(np.sum(forces * forces, axis=1))))
        converged = finite and rms_force <= spec.tolerance_kj_mol_nm

        checks: List[ValidationCheckResult] = [
            ValidationCheckResult(
                check_name="energy_monotonic_decrease",
                passed=e_final_kj <= e_init_kj,
                threshold="E_minimized <= E_initial",
                observed_value=f"Delta E = {e_final_kj - e_init_kj:.2f} kJ/mol",
                scope="Molecular mechanics energy minimization",
                message="Minimizer reduced total potential energy." if e_final_kj <= e_init_kj else "Energy increased during minimization.",
            ),
            ValidationCheckResult(
                check_name="energy_finite_and_stable",
                passed=finite,
                threshold="No NaN or Inf in potential energy",
                observed_value=f"E = {e_final_kj:.2f} kJ/mol",
                scope="Floating point numerical stability check",
                message="Potential energy/forces are finite." if finite else "Numerical instability detected.",
            ),
            ValidationCheckResult(
                check_name="unconstrained_rms_force_tolerance", passed=converged,
                threshold=f"RMS force <= {spec.tolerance_kj_mol_nm} kJ/(mol nm)",
                observed_value=f"{rms_force:.6g} kJ/(mol nm)",
                scope="Unconstrained Amber14 geometry minimization, capped iterations",
                message="Force tolerance reached." if converged else "Iteration cap reached without demonstrated force convergence.",
            ),
        ]

        all_passed = all(c.passed for c in checks)
        evidence_state = EvidenceState.NUMERICALLY_CHECKED_RESULT if all_passed else EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE

        prop_records: List[ScientificPropertyRecord] = [
            ScientificPropertyRecord(
                property_id=f"prop_openmm_e_{run_id}",
                name="minimized_potential_energy",
                entity_id=f"pdb_{spec.system_name}",
                entity_name=spec.system_name,
                entity_type="macromolecule",
                category=PropertyCategory.MOLECULAR_MECHANICS_ENERGY,
                value=round(e_final_kj, 2),
                units="kJ/mol",
                uncertainty=UncertaintyRecord(
                    uncertainty_type=UncertaintyType.UNQUANTIFIED,
                    unquantified_sources=["Amber14 force field parameter error", "Non-periodic vacuum boundary"],
                ),
                conditions=ConditionsRecord(solvent="vacuum", temperature_k=0.0),
                method=f"OpenMM Amber14 ({platform.getName()})",
                evidence_state=evidence_state,
                provenance_id=f"activity_openmm_{run_id}",
                checks=checks,
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Finite energy, energy decrease and unconstrained RMS force tolerance only",
            )
        ]

        return OpenMMResult(
            system_name=spec.system_name,
            platform_used=platform.getName(),
            num_particles=system.getNumParticles(),
            initial_energy_kj_mol=e_init_kj,
            minimized_energy_kj_mol=e_final_kj,
            converged=converged,
            rms_force_kj_mol_nm=rms_force,
            input_deck_verbatim=verbatim_deck,
            input_deck_sha256=deck_hash,
            checks=checks,
            property_records=prop_records,
        )
