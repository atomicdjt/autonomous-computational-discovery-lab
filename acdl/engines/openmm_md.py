"""Real, bounded OpenMM time integration with explicit preparation and diagnostics."""
import io
import hashlib
import math
import time
from pathlib import Path
from typing import Literal

import numpy as np
import openmm as mm
from openmm import app, unit
from pydantic import BaseModel, ConfigDict, Field, model_validator

from acdl.core.evidence import (
    ClaimClassification, ConditionsRecord, EvidenceOrigin, EvidenceState,
    PropertyCategory, ScientificPropertyRecord, UncertaintyRecord, ValidationCheckResult,
)
from acdl.core.serialization import atomic_write, canonical_json
from acdl.engines.molecular_openmm import ALANINE_DIPEPTIDE_PDB


class MDInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pdb_text: str = Field(default=ALANINE_DIPEPTIDE_PDB, min_length=1, max_length=1_000_000)
    system_name: str = Field(default="AlanineDipeptide", min_length=1, max_length=200)
    platform_name: Literal["CPU", "Reference", "OpenCL"] = "CPU"
    allow_platform_fallback: bool = True
    solvate: bool = False
    padding_nm: float = Field(default=0.6, ge=0.5, le=1.0, allow_inf_nan=False)
    ionic_strength_molar: float = Field(default=0.0, ge=0, le=0.3, allow_inf_nan=False)
    temperature_k: float = Field(default=298.15, ge=10, le=500, allow_inf_nan=False)
    timestep_fs: float = Field(default=1.0, ge=0.1, le=2.0, allow_inf_nan=False)
    friction_per_ps: float = Field(default=1.0, ge=0.1, le=10, allow_inf_nan=False)
    equilibration_steps: int = Field(default=200, ge=0, le=2000)
    production_steps: int = Field(default=1000, ge=20, le=20000)
    report_interval: int = Field(default=20, ge=10, le=1000)
    seed: int = Field(default=42, ge=1, le=2147483647)
    minimization_steps: int = Field(default=1000, ge=100, le=5000)
    max_particles: int = Field(default=3000, ge=22, le=5000)

    @model_validator(mode="after")
    def valid_protocol(self):
        if self.production_steps % self.report_interval or self.equilibration_steps % self.report_interval:
            raise ValueError("Equilibration and production steps must be multiples of the report interval.")
        if not self.solvate and self.ionic_strength_molar:
            raise ValueError("Ionic strength requires explicit solvent; vacuum protocol has no ions.")
        return self


class MDResult(BaseModel):
    system_name: str
    platform_requested: str
    platform_used: str
    platform_fallback: list[str]
    particles: int
    forcefield: str
    water_model: str | None
    nonbonded_method: str
    ensemble: str
    protocol: dict
    production_time_ps: float
    samples: list[dict]
    frames_angstrom: list[list[list[float]]]
    atoms: list[dict]
    bonds: list[list[int]]
    checks: list[ValidationCheckResult]
    property_records: list[ScientificPropertyRecord]
    diagnostics: dict
    artifact_names: list[str]


def run_md(spec: MDInput, output_dir: Path, run_id: str) -> MDResult:
    started = time.monotonic()
    output_dir.mkdir(parents=True, exist_ok=True)
    pdb = app.PDBFile(io.StringIO(spec.pdb_text))
    if len(pdb.positions) > spec.max_particles:
        raise ValueError("Input exceeds particle budget")
    coordinates = np.asarray(pdb.positions.value_in_unit(unit.nanometer))
    if not np.isfinite(coordinates).all():
        raise ValueError("PDB contains nonfinite coordinates")
    ff = app.ForceField("amber14-all.xml", "amber14/tip3pfb.xml")
    # createSystem is the actual parameter-coverage gate. No ligand parameters
    # are invented, omitted or transferred from a format conversion.
    ff.createSystem(pdb.topology, nonbondedMethod=app.NoCutoff, constraints=app.HBonds)
    modeller = app.Modeller(pdb.topology, pdb.positions)
    if spec.solvate:
        modeller.addSolvent(ff, model="tip3p", padding=spec.padding_nm * unit.nanometer,
            ionicStrength=spec.ionic_strength_molar * unit.molar, neutralize=True)
    if modeller.topology.getNumAtoms() > spec.max_particles:
        raise ValueError("Prepared system exceeds particle budget; reduce solvent padding or input size")
    system = ff.createSystem(modeller.topology,
        nonbondedMethod=app.PME if spec.solvate else app.NoCutoff,
        nonbondedCutoff=0.45 * unit.nanometer,
        constraints=app.HBonds, rigidWater=True)
    integrator = mm.LangevinMiddleIntegrator(spec.temperature_k * unit.kelvin,
        spec.friction_per_ps / unit.picosecond, spec.timestep_fs * unit.femtosecond)
    integrator.setRandomNumberSeed(spec.seed)
    fallbacks = []
    simulation = None
    for name in dict.fromkeys([spec.platform_name, *(["CPU", "Reference"] if spec.allow_platform_fallback else [])]):
        try:
            platform = mm.Platform.getPlatformByName(name)
            platform_properties = {"Threads": "2", "DeterministicForces": "true"} if name == "CPU" else {}
            simulation = app.Simulation(modeller.topology, system, integrator, platform, platform_properties)
            break
        except Exception as exc:
            fallbacks.append(f"{name}: {type(exc).__name__}: {exc}")
    if simulation is None:
        raise ValueError("No requested/fallback OpenMM platform could create this system")
    simulation.context.setPositions(modeller.positions)
    initial = simulation.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole)
    simulation.minimizeEnergy(tolerance=10 * unit.kilojoule_per_mole / unit.nanometer, maxIterations=spec.minimization_steps)
    minimized = simulation.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole)
    simulation.context.setVelocitiesToTemperature(spec.temperature_k * unit.kelvin, spec.seed)
    simulation.step(spec.equilibration_steps)
    with (output_dir / "topology.pdb").open("w", encoding="utf-8", newline="\n") as handle:
        app.PDBFile.writeFile(modeller.topology, simulation.context.getState(getPositions=True).getPositions(), handle)
    atomic_write(output_dir / "system.xml", mm.XmlSerializer.serialize(system))
    atomic_write(output_dir / "integrator.xml", mm.XmlSerializer.serialize(integrator))
    samples, frames = [], []
    dof = 3 * system.getNumParticles() - system.getNumConstraints()
    if any(isinstance(system.getForce(i), mm.CMMotionRemover) for i in range(system.getNumForces())):
        dof -= 3
    with (output_dir / "trajectory.dcd").open("wb") as trajectory_file:
        trajectory = app.DCDFile(trajectory_file, modeller.topology, spec.timestep_fs * unit.femtosecond,
            firstStep=spec.equilibration_steps, interval=spec.report_interval)
        for _ in range(spec.production_steps // spec.report_interval):
            simulation.step(spec.report_interval)
            state = simulation.context.getState(getEnergy=True, getPositions=True)
            potential = float(state.getPotentialEnergy().value_in_unit(unit.kilojoules_per_mole))
            kinetic = float(state.getKineticEnergy().value_in_unit(unit.kilojoules_per_mole))
            temperature = 2 * kinetic / (dof * unit.MOLAR_GAS_CONSTANT_R.value_in_unit(unit.kilojoules_per_mole / unit.kelvin))
            positions = np.asarray(state.getPositions(asNumpy=True).value_in_unit(unit.angstrom))
            if not all(math.isfinite(x) for x in (potential, kinetic, temperature)) or not np.isfinite(positions).all():
                raise ArithmeticError("Nonfinite MD state; stopping integration")
            trajectory.writeModel(state.getPositions(), periodicBoxVectors=state.getPeriodicBoxVectors())
            samples.append({"step": simulation.currentStep, "time_ps": float(state.getTime().value_in_unit(unit.picosecond)),
                "potential_kj_mol": potential, "kinetic_kj_mol": kinetic, "temperature_k": temperature})
            # UI uses compact but real coordinates; DCD retains every reported full frame.
            if len(frames) < 100:
                frames.append(positions[:22 if spec.solvate else spec.max_particles].tolist())
    simulation.saveCheckpoint(str(output_dir / "checkpoint.chk"))
    simulation.saveState(str(output_dir / "state.xml"))
    temperatures = np.array([s["temperature_k"] for s in samples])
    energy = np.array([s["potential_kj_mol"] for s in samples])
    checks = [
        ValidationCheckResult(check_name="parameterized_system", passed=True, scope="Amber14/TIP3P-FB template coverage", message="ForceField.createSystem accepted every residue."),
        ValidationCheckResult(check_name="finite_reported_states", passed=True, scope="Reported energies, kinetic temperatures and positions", message="All reported values are finite."),
        ValidationCheckResult(check_name="bounded_temperature", passed=bool(np.max(temperatures) < 3 * spec.temperature_k),
            threshold=f"All reported temperatures < {3 * spec.temperature_k:g} K",
            observed_value=f"max {np.max(temperatures):.3f} K", scope="Gross heating diagnostic; not proof of equilibration", message="Predeclared gross heating threshold checked."),
        ValidationCheckResult(check_name="minimization_energy_decrease", passed=bool(minimized <= initial),
            observed_value=f"initial {initial:.6g}; minimized {minimized:.6g} kJ/mol", scope="Energy reduction only; no convergence or affinity claim", message="Prepared-system energy reduction checked."),
    ]
    selected_platform = simulation.context.getPlatform().getName()
    evidence = EvidenceState.NUMERICALLY_CHECKED_RESULT if all(c.passed for c in checks) else EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE
    prop = ScientificPropertyRecord(property_id=f"md_mean_potential_{run_id}", name="production_mean_potential_energy",
        entity_id=f"pdb_sha256:{hashlib.sha256(spec.pdb_text.encode()).hexdigest()}",
        entity_name=spec.system_name, entity_type="molecular_system", category=PropertyCategory.MOLECULAR_MECHANICS_ENERGY,
        value=float(np.mean(energy)), units="kJ/mol", method="OpenMM Amber14 LangevinMiddle, constrained H bonds",
        conditions=ConditionsRecord(temperature_k=spec.temperature_k, solvent="TIP3P-FB explicit water" if spec.solvate else "vacuum",
            ionic_strength_molar=spec.ionic_strength_molar if spec.solvate else None,
            ensemble="NVT periodic" if spec.solvate else "Langevin thermostatted nonperiodic vacuum"),
        uncertainty=UncertaintyRecord(unquantified_sources=["Short correlated trajectory; effective sample size not established", "Force-field/solvent model error", "Equilibration and sampling adequacy"]),
        evidence_state=evidence, provenance_id=f"activity_md_{run_id}", checks=checks,
        origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION, claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
        validation_scope="Bounded short trajectory and reported-state sanity; equilibrium and free energy not demonstrated")
    atom_list = list(modeller.topology.atoms())[:len(frames[0])]
    result = MDResult(system_name=spec.system_name, platform_requested=spec.platform_name, platform_used=selected_platform,
        platform_fallback=fallbacks, particles=system.getNumParticles(), forcefield="amber14-all.xml",
        water_model="TIP3P-FB" if spec.solvate else None, nonbonded_method="PME 0.45 nm cutoff" if spec.solvate else "NoCutoff",
        ensemble=prop.conditions.ensemble, protocol=spec.model_dump(exclude={"pdb_text"}), production_time_ps=spec.production_steps * spec.timestep_fs / 1000,
        samples=samples, frames_angstrom=frames, atoms=[{"index": a.index, "element": a.element.symbol, "name": a.name} for a in atom_list],
        bonds=[[a.index, b.index] for a, b in modeller.topology.bonds() if a.index < len(atom_list) and b.index < len(atom_list)],
        checks=checks, property_records=[prop], diagnostics={
            "mean_temperature_k": float(np.mean(temperatures)), "temperature_min_k": float(np.min(temperatures)),
            "temperature_max_k": float(np.max(temperatures)), "potential_range_kj_mol": float(np.ptp(energy)),
            "degrees_of_freedom": dof, "elapsed_seconds": time.monotonic() - started,
            "equilibration": "A warm-up stage was executed; equilibrium is not established by this short run.",
            "replay": "Procedural; checkpoints require compatible OpenMM/platform/hardware. XML state is portable state, not bit-identical RNG continuation.",
            "viewer_scope": "First 22 atoms (solute) only" if spec.solvate else "Full input system",
        }, artifact_names=["topology.pdb", "trajectory.dcd", "checkpoint.chk", "state.xml", "system.xml", "integrator.xml", "diagnostics.csv"])
    columns = list(samples[0])
    atomic_write(output_dir / "diagnostics.csv", ",".join(columns) + "\n" + "\n".join(",".join(str(row[col]) for col in columns) for row in samples) + "\n")
    atomic_write(output_dir / "trajectory_summary.json", canonical_json(result.model_dump(mode="json")))
    return result
