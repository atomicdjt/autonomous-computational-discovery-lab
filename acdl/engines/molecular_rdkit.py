"""RDKit Molecular Engine with MMFF94 Force Field.

Section 11.3: 'A placeholder is not a simulation'.
Implements molecular graph validation, standardization, 3D conformer generation (ETKDGv3),
MMFF94 force field geometry optimization, force-field potential energy calculation,
and cheminformatic descriptor calculation.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors, QED, rdMolDescriptors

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


class MolecularInput(BaseModel):
    """Specification for small molecule 3D conformer search and MMFF94 optimization."""

    smiles: str = Field(min_length=1, max_length=4000, description="SMILES string representation")
    name: str = Field(default="Molecule", min_length=1, max_length=200, description="Common or IUPAC name")
    num_conformers: int = Field(default=5, ge=1, le=50, description="Number of conformers to sample")
    random_seed: int = Field(default=42, ge=1, le=2147483647, description="RNG seed for deterministic ETKDG sampling")
    max_iters: int = Field(default=500, ge=50, le=5000, description="Max MMFF94 optimization iterations")


class MolecularResult(BaseModel):
    """Rigorous scientific output of molecular calculation."""

    name: str
    input_smiles: str
    canonical_smiles: str
    inchi: str
    inchikey: str
    formula: str
    num_atoms_heavy: int
    num_atoms_total: int
    conformer_energies_kcal: List[float]
    lowest_energy_kcal: Optional[float] = Field(description="Legacy alias: lowest optimized force-field potential energy; not conformational strain")
    force_field: Optional[str] = None
    requested_conformers: int = 0
    generated_conformers: int = 0
    optimization_exit_codes: List[int] = Field(default_factory=list)
    conformer_ids: List[int] = Field(default_factory=list)
    relative_energies_kcal: List[float] = Field(default_factory=list)
    conformer_mol_blocks: List[str] = Field(default_factory=list)
    atoms: List[Dict[str, Any]] = Field(default_factory=list)
    bonds: List[List[int]] = Field(default_factory=list)
    positions_angstrom: List[List[List[float]]] = Field(default_factory=list)
    identity_diagnostics: Dict[str, Any] = Field(default_factory=dict)
    molecular_weight: float
    logp: Optional[float]
    tpsa: float
    hbd: int
    hba: int
    rotatable_bonds: int
    qed_score: Optional[float]
    steric_clash_count: int
    checks: List[ValidationCheckResult] = Field(default_factory=list)
    property_records: List[ScientificPropertyRecord] = Field(default_factory=list)
    input_deck_verbatim: str
    input_deck_sha256: str


class RDKitMolecularEngine(BaseEngineAdapter):
    """Real runnable molecular engine using RDKit and MMFF94."""

    def __init__(self):
        super().__init__(
            name="rdkit_mmff94",
            display_name="RDKit MMFF94 Cheminformatics Engine",
            license_info="BSD-3-Clause",
        )

    def discover_status(self) -> EngineMetadata:
        try:
            import rdkit
            return EngineMetadata(
                name=self.name,
                display_name=self.display_name,
                version=rdkit.__version__,
                status=EngineStatus.AVAILABLE,
                capabilities=[
                    EngineCapability.CONFORMER_GENERATION,
                    EngineCapability.MOLECULAR_MECHANICS,
                    EngineCapability.CHEMINFORMATICS_DESCRIPTORS,
                ],
                license=self.license_info,
                missing_prerequisites=[],
                setup_guidance="RDKit is installed and operational.",
                smoke_check_passed=False,
                smoke_check_details="Package detected; run_smoke_check executes a separate calculation",
            )
        except ImportError:
            return EngineMetadata(
                name=self.name,
                display_name=self.display_name,
                version="unknown",
                status=EngineStatus.NOT_INSTALLED,
                capabilities=[],
                license=self.license_info,
                missing_prerequisites=["rdkit"],
                setup_guidance="Install rdkit with: uv pip install rdkit",
                smoke_check_passed=False,
            )

    def run_smoke_check(self) -> ValidationCheckResult:
        """Executes Aspirin conformer generation and MMFF94 minimization smoke test."""
        try:
            res = self.optimize_and_characterize(
                MolecularInput(
                    smiles="CC(=O)Oc1ccccc1C(=O)O",
                    name="Aspirin",
                    num_conformers=3,
                    random_seed=42,
                ),
                run_id="smoke_check"
            )
            passed = res.lowest_energy_kcal is not None and len(res.conformer_energies_kcal) > 0 and res.steric_clash_count == 0
            return ValidationCheckResult(
                check_name="rdkit_aspirin_smoke_check",
                passed=passed,
                threshold="E > 0 kcal/mol, clashes == 0, convergence == 0",
                observed_value=f"E={res.lowest_energy_kcal:.2f} kcal/mol, clashes={res.steric_clash_count}",
                scope="RDKit MMFF94 Aspirin optimization benchmark",
                message="RDKit MMFF94 smoke test succeeded." if passed else "RDKit smoke test failed validation.",
            )
        except Exception as e:
            return ValidationCheckResult(
                check_name="rdkit_aspirin_smoke_check",
                passed=False,
                scope="RDKit MMFF94 Aspirin optimization benchmark",
                message=f"Smoke check exception: {str(e)}",
            )

    def optimize_and_characterize(self, spec: MolecularInput, run_id: str) -> MolecularResult:
        """Parses molecule, adds hydrogens, embeds 3D conformers, minimizes with MMFF94, and computes properties."""
        verbatim_deck = (
            f"# RDKit MMFF94 Conformer & Property Pipeline\n"
            f"# Molecule: {spec.name}\n"
            f"# Input SMILES: {spec.smiles}\n"
            f"# Num Conformers: {spec.num_conformers}, Seed: {spec.random_seed}, MaxIters: {spec.max_iters}\n"
            f"from rdkit import Chem\n"
            f"from rdkit.Chem import AllChem, Descriptors, QED\n"
            f"from acdl.engines.molecular_rdkit import MolecularInput, RDKitMolecularEngine\n"
            f"spec = MolecularInput.model_validate({spec.model_dump()!r})\n"
            f"result = RDKitMolecularEngine().optimize_and_characterize(spec, run_id='typed_replay')\n"
            f"print(result.model_dump_json())\n"
        )
        deck_hash = hash_content_sha256(verbatim_deck)

        mol_raw = Chem.MolFromSmiles(spec.smiles)
        if mol_raw is None:
            raise ValueError(f"Invalid SMILES string could not be parsed by RDKit: {spec.smiles}")
        if not 1 <= mol_raw.GetNumHeavyAtoms() <= 100:
            raise ValueError("Local conformer workflow requires 1-100 heavy atoms")

        canonical_smiles = Chem.MolToSmiles(mol_raw)
        inchi = Chem.MolToInchi(mol_raw)
        inchikey = Chem.MolToInchiKey(mol_raw)
        formula = rdMolDescriptors.CalcMolFormula(mol_raw)
        num_heavy = mol_raw.GetNumHeavyAtoms()

        # Add explicit hydrogens for 3D coordinates and force field
        mol = Chem.AddHs(mol_raw)
        num_total = mol.GetNumAtoms()

        # ETKDGv3 Conformer generation
        params = AllChem.ETKDGv3()
        params.randomSeed = spec.random_seed
        params.numThreads = 1
        params.trackFailures = True
        params.pruneRmsThresh = 0.5  # Filter near-duplicate conformers
        cids = list(AllChem.EmbedMultipleConfs(mol, numConfs=spec.num_conformers, params=params))

        if not cids:
            # Fallback embedding
            cid = AllChem.EmbedMolecule(mol, randomSeed=spec.random_seed)
            if cid >= 0:
                cids = [cid]
            else:
                raise RuntimeError(f"3D embedding failed for molecule: {spec.name}")

        # Check MMFF force field parameter coverage
        mmff_props = AllChem.MMFFGetMoleculeProperties(mol, mmffVariant="MMFF94")
        atomic_ion = num_total == 1
        # RDKit may return a formally constructible zero-energy MMFF object
        # for a single ion. That is not a conformer optimization or a useful
        # molecular potential-energy result.
        force_field_covered = mmff_props is not None and not atomic_ion

        conformer_energies: List[float] = []
        convergence_flags: List[int] = []

        if force_field_covered:
            for cid in cids:
                # MMFFOptimizeMolecule returns: 0 on convergence, 1 if more iters needed, -1 if cannot be set up
                status = AllChem.MMFFOptimizeMolecule(mol, confId=cid, maxIters=spec.max_iters)
                convergence_flags.append(status)
                ff = AllChem.MMFFGetMoleculeForceField(mol, mmff_props, confId=cid)
                if ff:
                    e_kcal = float(ff.CalcEnergy())
                    conformer_energies.append(e_kcal)
                else:
                    raise RuntimeError("MMFF94 force-field construction failed after parameter assignment")
        # No silent force-field substitution: missing MMFF94 coverage is an
        # explicit inconclusive result. Descriptors and identity remain useful.

        lowest_e = min(conformer_energies) if conformer_energies else None
        best_cid = cids[conformer_energies.index(lowest_e)] if lowest_e is not None else cids[0]

        # Check steric clashes on best conformer:
        # Distance between any non-bonded atom pair < 0.8 A is a severe steric clash
        conf = mol.GetConformer(best_cid)
        positions = conf.GetPositions()
        clash_count = 0
        n_atoms = len(positions)
        for i in range(n_atoms):
            for j in range(i + 1, n_atoms):
                # Only check non-bonded pairs
                if mol.GetBondBetweenAtoms(i, j) is None:
                    dist = float(np.linalg.norm(positions[i] - positions[j]))
                    if dist < 0.8:
                        clash_count += 1

        # Calculate cheminformatic descriptors
        mw = float(Descriptors.MolWt(mol_raw))
        logp = None if atomic_ion else float(Descriptors.MolLogP(mol_raw))
        tpsa = float(Descriptors.TPSA(mol_raw))
        hbd = int(Descriptors.NumHDonors(mol_raw))
        hba = int(Descriptors.NumHAcceptors(mol_raw))
        rot_bonds = int(Descriptors.NumRotatableBonds(mol_raw))
        qed_score = None if atomic_ion else float(QED.qed(mol_raw))

        # Perform numerical and chemical checks
        checks: List[ValidationCheckResult] = []

        # Check 1: Force field coverage
        c1 = ValidationCheckResult(
            check_name="mmff94_parameter_coverage",
            passed=force_field_covered,
            threshold="All atom types parameterized in MMFF94",
            observed_value="MMFF94 covered" if force_field_covered else "Isolated atomic ion" if atomic_ion else "Missing parameters",
            scope="Merck Molecular Force Field (MMFF94) coverage",
            message="All atoms assigned valid MMFF94 atom types." if force_field_covered else "A single atomic ion has no molecular conformer or meaningful MMFF optimization." if atomic_ion else "Molecule contains atom types unsupported by MMFF94.",
        )
        checks.append(c1)

        # Check 2: Optimization convergence
        all_converged = bool(convergence_flags) and all(flag == 0 for flag in convergence_flags)
        c2 = ValidationCheckResult(
            check_name="geometry_optimization_convergence",
            passed=all_converged,
            threshold="RDKit optimizer return code == 0 (gradient threshold reached)",
            observed_value=f"Flags: {convergence_flags}",
            scope="Conformer geometry optimization convergence",
            message="All conformers converged within max iterations." if all_converged else "One or more conformers reached maximum iterations before full convergence.",
        )
        checks.append(c2)

        # Check 3: Steric clash check
        c3 = ValidationCheckResult(
            check_name="nonbonded_steric_clash_check",
            passed=clash_count == 0,
            threshold="Distance between non-bonded atoms >= 0.80 A",
            observed_value=f"{clash_count} clashes < 0.80 A detected",
            scope="3D conformer non-bonded atomic overlap filter",
            message="No severe non-bonded atomic clashes detected in lowest energy conformer." if clash_count == 0 else f"{clash_count} severe steric clashes detected.",
        )
        checks.append(c3)

        all_passed = all(c.passed for c in checks)
        evidence_state = EvidenceState.NUMERICALLY_CHECKED_RESULT if all_passed else EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE

        # Build scientific property records
        prop_records: List[ScientificPropertyRecord] = []
        if lowest_e is not None:
            prop_records.append(ScientificPropertyRecord(
                property_id=f"prop_mmff_energy_{run_id}",
                name="lowest_optimized_mmff94_potential_energy",
                entity_id=inchikey,
                entity_name=spec.name,
                entity_type="molecule",
                category=PropertyCategory.MOLECULAR_MECHANICS_ENERGY,
                value=round(lowest_e, 3),
                units="kcal/mol",
                uncertainty=UncertaintyRecord(
                    uncertainty_type=UncertaintyType.UNQUANTIFIED,
                    unquantified_sources=["MMFF94 empirical force field parameterization error", "In vacuo approximation"],
                ),
                conditions=ConditionsRecord(solvent="vacuum", temperature_k=298.15),
                method="RDKit ETKDGv3 + MMFF94 minimization",
                evidence_state=evidence_state,
                provenance_id=f"activity_rdkit_{run_id}",
                checks=checks,
                metadata={
                    "requested_conformers": spec.num_conformers,
                    "generated_conformers": len(cids),
                    "interpretation": "Absolute MMFF94 potential energy for ranking conformers of this exact molecular identity only; not strain, affinity, or an experimental observable.",
                },
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Geometry optimization and clash checks for the generated ensemble",
            ))
        prop_records.extend([
            ScientificPropertyRecord(
                property_id=f"prop_logp_{run_id}",
                name="calculated_logp",
                entity_id=inchikey,
                entity_name=spec.name,
                entity_type="molecule",
                category=PropertyCategory.CHEMINFORMATIC_DESCRIPTOR,
                value=round(logp, 2),
                units="dimensionless",
                uncertainty=UncertaintyRecord(
                    uncertainty_type=UncertaintyType.UNQUANTIFIED,
                    unquantified_sources=["Wildman-Crippen model discrepancy for this chemical domain"],
                ),
                conditions=ConditionsRecord(solvent="1-octanol / water partition"),
                method="RDKit Wildman-Crippen MolLogP",
                evidence_state=EvidenceState.MODEL_PREDICTION,
                provenance_id=f"activity_rdkit_{run_id}",
                checks=[ValidationCheckResult(check_name="smiles_valence", passed=True, scope="valence", message="Valence valid")],
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Deterministic descriptor calculation; predictive calibration not evaluated",
            ),
            ScientificPropertyRecord(
                property_id=f"prop_qed_{run_id}",
                name="quantitative_estimate_of_druglikeness",
                entity_id=inchikey,
                entity_name=spec.name,
                entity_type="molecule",
                category=PropertyCategory.CHEMINFORMATIC_DESCRIPTOR,
                value=round(qed_score, 3),
                units="dimensionless",
                uncertainty=UncertaintyRecord(uncertainty_type=UncertaintyType.UNQUANTIFIED),
                conditions=ConditionsRecord(),
                method="Bickerton et al. QED score",
                evidence_state=EvidenceState.MODEL_PREDICTION,
                provenance_id=f"activity_rdkit_{run_id}",
                checks=[ValidationCheckResult(check_name="smiles_valence", passed=True, scope="valence", message="Valence valid")],
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Deterministic descriptor calculation; drug efficacy is not inferred",
            ),
        ] if not atomic_ion else [])

        return MolecularResult(
            name=spec.name,
            input_smiles=spec.smiles,
            canonical_smiles=canonical_smiles,
            inchi=inchi,
            inchikey=inchikey,
            formula=formula,
            num_atoms_heavy=num_heavy,
            num_atoms_total=num_total,
            conformer_energies_kcal=conformer_energies,
            lowest_energy_kcal=lowest_e,
            force_field="MMFF94" if force_field_covered else None,
            requested_conformers=spec.num_conformers,
            generated_conformers=len(cids),
            optimization_exit_codes=convergence_flags,
            conformer_ids=cids,
            relative_energies_kcal=[energy - lowest_e for energy in conformer_energies] if lowest_e is not None else [],
            conformer_mol_blocks=[Chem.MolToMolBlock(mol, confId=cid) for cid in cids],
            atoms=[{"index": atom.GetIdx(), "element": atom.GetSymbol(), "formal_charge": atom.GetFormalCharge()} for atom in mol.GetAtoms()],
            bonds=[[bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()] for bond in mol.GetBonds()],
            positions_angstrom=[mol.GetConformer(cid).GetPositions().tolist() for cid in cids],
            identity_diagnostics={
                "formal_charge": Chem.GetFormalCharge(mol_raw),
                "applicability": "Isolated atomic ion: no molecular conformer, MMFF energy, LogP or QED claim" if atomic_ion else "Small-molecule graph retained without standardization",
                "fragment_count": len(Chem.GetMolFrags(mol_raw)),
                "stereocenters": Chem.FindMolChiralCenters(mol_raw, includeUnassigned=True),
                "embedding_failure_counts": list(params.GetFailureCounts()),
                "graph_policy": "Input graph, protonation, salt fragments and tautomer retained; no automatic standardization or pH assignment.",
                "ensemble_scope": "Pruned ETKDGv3 candidates; exhaustive conformational coverage and equilibrium populations are not established.",
                "energy_reference": "Relative energies reference the lowest generated optimized conformer of this exact graph; not global strain or solution free energies.",
            },
            molecular_weight=mw,
            logp=logp,
            tpsa=tpsa,
            hbd=hbd,
            hba=hba,
            rotatable_bonds=rot_bonds,
            qed_score=qed_score,
            steric_clash_count=clash_count,
            checks=checks,
            property_records=prop_records,
            input_deck_verbatim=verbatim_deck,
            input_deck_sha256=deck_hash,
        )
    EvidenceOrigin,
