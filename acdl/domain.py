"""Shared local research and execution contracts for CLI, API and UI."""
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from acdl.core.execution_plan import ResourceLimits
from acdl.core.serialization import safe_identifier


class MethodKind(str, Enum):
    MATERIALS = "materials_eos"
    MOLECULAR = "molecular_conformers"
    OPENMM_MINIMIZE = "openmm_minimize"
    OPENMM_MD = "openmm_md"
    ADAPTIVE_EOS = "adaptive_eos"


class ResearchProject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str = "local"
    title: str = Field(default="Local research", min_length=1, max_length=200)
    question: str = Field(default="Inspect bounded local calculations", min_length=1, max_length=4000)
    observable: str = Field(default="", max_length=200)
    units: str = Field(default="", max_length=100)
    hypotheses: list[str] = Field(default_factory=list, max_length=20)
    falsification_criteria: list[str] = Field(default_factory=list, max_length=20)
    assumptions: list[str] = Field(default_factory=list, max_length=20)

    _safe_id = field_validator("project_id")(safe_identifier)


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_id: str
    project_id: str = "local"
    identity: str = Field(min_length=1, max_length=2000)
    name: str = Field(min_length=1, max_length=200)
    namespace: str = Field(default="user", max_length=100)
    support_source_ids: list[str] = Field(default_factory=list, max_length=100)
    refutation_source_ids: list[str] = Field(default_factory=list, max_length=100)
    uncertainty_rationale: str = Field(default="Not quantified", max_length=2000)

    _safe_id = field_validator("candidate_id", "project_id")(safe_identifier)


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_id: str
    project_id: str = "local"
    kind: MethodKind
    parameters: dict[str, Any]
    question: str = Field(default="", max_length=4000)
    source_records: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    limits: ResourceLimits = Field(default_factory=lambda: ResourceLimits(
        max_walltime_seconds=180, max_cpu_cores=2, max_memory_mb=2048,
        max_disk_mb=64, max_retries=1, authorized_external_spend_usd=0,
    ))

    _safe_id = field_validator("campaign_id", "project_id")(safe_identifier)


METHOD_CATALOG = {
    "materials_eos": {"engine": "ase_emt", "inputs": "FCC Al/Cu/Ag/Au/Ni/Pd/Pt", "outputs": "a0 (Å), B0 (GPa), V0 (Å³)", "scope": "Static EMT model; isotropic EOS", "cost": "Local, usually seconds", "license": "ASE LGPL"},
    "molecular_conformers": {"engine": "rdkit_mmff94", "inputs": "Validated small-molecule SMILES with MMFF94 coverage", "outputs": "Conformers/SDF, potential energy (kcal/mol), descriptors", "scope": "Fixed graph, charge and stereochemistry; no affinity inference", "cost": "Local, capped ensemble", "license": "RDKit BSD"},
    "openmm_minimize": {"engine": "openmm", "inputs": "Explicitly parameterizable PDB", "outputs": "Potential energy and numerical checks", "scope": "Amber14 template coverage; vacuum minimization", "cost": "Local, capped iterations", "license": "OpenMM MIT/LGPL"},
    "openmm_md": {"engine": "openmm", "inputs": "Parameterizable PDB, bounded Langevin NVT protocol", "outputs": "Trajectory, state, checkpoint, energy/temperature diagnostics", "scope": "Short stability demonstration; does not establish equilibrium sampling or binding free energy", "cost": "Local CPU/Reference default; no paid services", "license": "OpenMM MIT/LGPL"},
    "adaptive_eos": {"engine": "ase_emt", "inputs": "FCC EMT metal; bounded coarse-to-refined sampling", "outputs": "Iteration history, held-out energy residuals", "scope": "Deterministic diagnostic-directed heuristic; not Bayesian optimization", "cost": "Local, max three grids", "license": "ASE LGPL"},
}
