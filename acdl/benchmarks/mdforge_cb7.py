"""Source-audited MDForge Bromantane-CB[7] literature case.

ACDL does not reproduce the MDForge alchemical calculation. This module audits
the primary paper, performs only a separately labelled RDKit guest sanity check,
and prevents an imported result from becoming an ACDL benchmark claim.
"""

from typing import List, Optional

from pydantic import BaseModel, Field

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
from acdl.engines.molecular_rdkit import MolecularInput, RDKitMolecularEngine


PAPER_URL = "https://arxiv.org/abs/2606.12916"
PAPER_VERSION = "arXiv:2606.12916v2 (2026-09-19)"
REPOSITORY_URL = "https://github.com/Zehong-Wang/MDForge"
REPOSITORY_COMMIT = "434fa1d492212c212ef85a1996f86f3e8109132f"


class MDForgeBenchmarkResult(BaseModel):
    benchmark_id: str = "mdforge_bromantane_cb7_source_audit"
    title: str = "MDForge Bromantane-CB[7] Source Audit"
    host_name: str = "Cucurbit[7]uril (CB[7])"
    guest_name: str = "Bromantane"
    guest_smiles: str = "Brc1ccc(NC2C3CC4CC(C3)CC2C4)cc1"
    experimental_protocol: str = "Competition 1H NMR against FMTA"
    experimental_conditions: str = "Three guest-ratio mixtures; temperature, buffer, and uncertainty are not specified in the accessible paper text."
    experimental_relative_constant: float = 4.26
    experimental_replicates: int = 3
    reference_fmta_ka_molar_inv: float = 2.0e12
    experimental_ka_molar_inv: float = 8.0e12
    source_reported_delta_g_kcal_mol: float = -17.6
    source_reported_uncertainty_kcal_mol: Optional[float] = None
    computed_delta_g_kcal_mol: Optional[float] = None
    delta_delta_g_kcal_mol: Optional[float] = None
    within_chemical_accuracy: Optional[bool] = None
    task_classification: ClaimClassification = ClaimClassification.IMPORTED_LITERATURE_RESULT
    evidence_state: EvidenceState = EvidenceState.IMPORTED_OBSERVATION
    acdl_executed_binding_free_energy: bool = False
    source_url: str = PAPER_URL
    source_version: str = PAPER_VERSION
    repository_url: str = REPOSITORY_URL
    repository_commit: str = REPOSITORY_COMMIT
    limitations: List[str] = Field(default_factory=lambda: [
        "ACDL did not execute MDForge, APR, MBAR, or a host-guest binding free-energy calculation.",
        "The paper reports Ka approximately 8e12 M^-1 and source-reported Delta G approximately -17.6 kcal/mol; it does not support the prior ACDL 4.2e9/-13.1/-13.8 comparison.",
        "The repository does not vendor the prospective Bromantane raw NMR or calculated free-energy output; the paper figure/text are the accessible source record.",
        "The local RDKit calculation checks only the guest graph and an optimized MMFF94 conformer. It is unrelated to CB[7] affinity.",
        "One prospective host-guest measurement does not qualify ACDL or establish protein-ligand performance.",
    ])
    property_records: List[ScientificPropertyRecord] = Field(default_factory=list)
    checks: List[ValidationCheckResult] = Field(default_factory=list)


class MDForgeBromantaneCB7Benchmark:
    def __init__(self):
        self.rdkit_engine = RDKitMolecularEngine()

    def run_benchmark_audit(self, run_id: str = "bm_cb7_01") -> MDForgeBenchmarkResult:
        defaults = MDForgeBenchmarkResult()
        mol_res = self.rdkit_engine.optimize_and_characterize(
            MolecularInput(smiles=defaults.guest_smiles, name="Bromantane", num_conformers=5, random_seed=42),
            run_id=f"{run_id}_bromantane",
        )
        source_check = ValidationCheckResult(
            check_name="primary_source_value_reconciliation", passed=True,
            threshold="Paper v2 section 5.5/Figure 4 values match recorded Ka and source-reported Delta G",
            observed_value="Krel=4.26 (n=3); Ka~8e12 M^-1; Delta Gexp~-17.6 kcal/mol",
            scope="Transcription from MDForge v2; not independent experimental verification",
            message="Primary source contradicts the legacy ACDL benchmark constants and accuracy claim.",
        )
        no_reproduction = ValidationCheckResult(
            check_name="acdl_binding_free_energy_execution", passed=False,
            threshold="Executed host-guest protocol with auditable inputs and diagnostics",
            observed_value="No ACDL host-guest free-energy run", scope="Independent computational reproduction",
            message="Classification remains imported literature and is not benchmark qualified.",
        )
        guest_check = ValidationCheckResult(
            check_name="local_guest_structure_sanity", passed=mol_res.steric_clash_count == 0,
            threshold="No severe nonbonded clashes in the selected RDKit conformer",
            observed_value=f"{mol_res.steric_clash_count} clashes",
            scope="Local Bromantane graph/conformer only; no host and no affinity calculation",
            message="Local guest-only check completed independently of the literature result.",
        )
        source_ids = [PAPER_VERSION, f"github:{REPOSITORY_COMMIT}"]
        ka_record = ScientificPropertyRecord(
            property_id=f"prop_exp_ka_{run_id}", name="association_constant_ka", entity_id="complex_bromantane_cb7",
            entity_name="Bromantane : CB[7] Complex", entity_type="host_guest_complex",
            category=PropertyCategory.EXPERIMENTAL_ASSOCIATION_KA, value=8.0e12, units="M^-1",
            uncertainty=UncertaintyRecord(uncertainty_type=UncertaintyType.UNQUANTIFIED,
                unquantified_sources=["Paper gives an approximate value without a numerical uncertainty"]),
            conditions=ConditionsRecord(extra={"replicate_mixtures": 3, "reference_guest": "FMTA", "Krel": 4.26}),
            method="Imported MDForge competition 1H NMR result", evidence_state=EvidenceState.IMPORTED_OBSERVATION,
            provenance_id=f"source_mdforge_{run_id}", checks=[source_check], origin=EvidenceOrigin.IMPORTED_LITERATURE_RESULT,
            claim_classification=ClaimClassification.IMPORTED_LITERATURE_RESULT,
            validation_scope="Source transcription audit only", source_ids=source_ids,
        )
        dg_record = ScientificPropertyRecord(
            property_id=f"prop_exp_dg_{run_id}", name="source_reported_standard_binding_free_energy",
            entity_id="complex_bromantane_cb7", entity_name="Bromantane : CB[7] Complex", entity_type="host_guest_complex",
            category=PropertyCategory.STANDARD_BINDING_FREE_ENERGY, value=-17.6, units="kcal/mol",
            uncertainty=UncertaintyRecord(uncertainty_type=UncertaintyType.UNQUANTIFIED,
                unquantified_sources=["Paper gives an approximate value without a numerical uncertainty", "Temperature/standard-state detail not stated in accessible text"]),
            conditions=ConditionsRecord(standard_state="Paper labels value as experimental binding free energy; exact convention not restated"),
            method="Imported value reported in MDForge Figure 4/section 5.5", evidence_state=EvidenceState.IMPORTED_OBSERVATION,
            provenance_id=f"source_mdforge_{run_id}", checks=[source_check], origin=EvidenceOrigin.IMPORTED_LITERATURE_RESULT,
            claim_classification=ClaimClassification.IMPORTED_LITERATURE_RESULT,
            validation_scope="Source transcription audit only", source_ids=source_ids,
        )
        return MDForgeBenchmarkResult(property_records=[ka_record, dg_record], checks=[source_check, no_reproduction, guest_check])
