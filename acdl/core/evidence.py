"""Scientific claims and evidence vocabulary for ACDL.

Implements the strict 7-state evidence ontology mandated in Section 2:
1. Imported observation
2. Model prediction
3. Computed result
4. Numerically checked result
5. Benchmark qualified
6. Experimentally corroborated
7. Unresolved, failed, or inconclusive

Zero collapsing into a generic 'validated' badge. Strict separation between
docking scores, molecular mechanics energies, endpoint scores (MM/GBSA),
free energies, and experimental assay readouts (Kd, Ki, IC50).
"""

from enum import Enum
import math
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class ScientificIntegrityError(Exception):
    """Raised when scientific claims violate ontological boundaries or conflate distinct endpoints."""
    pass


class EvidenceState(str, Enum):
    """The 7 strict evidence states of the scientific discovery platform."""

    IMPORTED_OBSERVATION = "imported_observation"
    MODEL_PREDICTION = "model_prediction"
    COMPUTED_RESULT = "computed_result"
    NUMERICALLY_CHECKED_RESULT = "numerically_checked_result"
    BENCHMARK_QUALIFIED = "benchmark_qualified"
    EXPERIMENTALLY_CORROBORATED = "experimentally_corroborated"
    UNRESOLVED_FAILED_INCONCLUSIVE = "unresolved_failed_inconclusive"

    @property
    def badge(self) -> str:
        """Formatted plain-language badge."""
        badges = {
            EvidenceState.IMPORTED_OBSERVATION: "[Imported Observation]",
            EvidenceState.MODEL_PREDICTION: "[Model Prediction]",
            EvidenceState.COMPUTED_RESULT: "[Computed Result (Unverified)]",
            EvidenceState.NUMERICALLY_CHECKED_RESULT: "[Numerically Checked Result]",
            EvidenceState.BENCHMARK_QUALIFIED: "[Benchmark Qualified]",
            EvidenceState.EXPERIMENTALLY_CORROBORATED: "[Experimentally Corroborated]",
            EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE: "[Unresolved / Inconclusive]",
        }
        return badges[self]

    @property
    def plain_language_description(self) -> str:
        descriptions = {
            EvidenceState.IMPORTED_OBSERVATION: (
                "A value imported directly from an identified external source, "
                "with original context and all transformations recorded."
            ),
            EvidenceState.MODEL_PREDICTION: (
                "An estimate from an empirical, ML, semiempirical, or scoring model. "
                "Not a direct physical simulation or experimental measurement."
            ),
            EvidenceState.COMPUTED_RESULT: (
                "An output of a specified numerical or physical calculation. "
                "A successful program exit establishes execution, not scientific soundness."
            ),
            EvidenceState.NUMERICALLY_CHECKED_RESULT: (
                "Passed declared structural, numerical, and convergence checks at declared tolerances. "
                "Convergence within a numerical protocol does not establish agreement with nature."
            ),
            EvidenceState.BENCHMARK_QUALIFIED: (
                "Performance was evaluated against a predeclared relevant benchmark "
                "with disclosed data selection, leakage controls, and uncertainty."
            ),
            EvidenceState.EXPERIMENTALLY_CORROBORATED: (
                "The exact physical entity and property were measured under an identified wet-lab protocol "
                "with controls, replicates, and linkable raw records."
            ),
            EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE: (
                "Inputs, execution, convergence, uncertainty, or evidence are insufficient or contradictory. "
                "Failure/diagnostics are preserved; not silently converted to success."
            ),
        }
        return descriptions[self]


class EvidenceOrigin(str, Enum):
    UNKNOWN_LEGACY = "UNKNOWN_LEGACY"
    IMPORTED_LITERATURE_RESULT = "IMPORTED_LITERATURE_RESULT"
    IMPORTED_EXTERNAL_DATA = "IMPORTED_EXTERNAL_DATA"
    INDEPENDENTLY_EXECUTED_CALCULATION = "INDEPENDENTLY_EXECUTED_CALCULATION"
    SUBMITTED_OBSERVATION = "SUBMITTED_OBSERVATION"


class ClaimClassification(str, Enum):
    IMPORTED_LITERATURE_RESULT = "IMPORTED_LITERATURE_RESULT"
    INDEPENDENTLY_EXECUTED_CALCULATION = "INDEPENDENTLY_EXECUTED_CALCULATION"
    VALIDATED_BENCHMARK_COMPARISON = "VALIDATED_BENCHMARK_COMPARISON"
    UNVERIFIED_OR_INCONCLUSIVE = "UNVERIFIED_OR_INCONCLUSIVE"


class PropertyCategory(str, Enum):
    """Distinct categories of physical and computational properties."""

    # Molecular categories
    DOCKING_SCORE = "docking_score"
    MOLECULAR_MECHANICS_ENERGY = "molecular_mechanics_energy"
    ENDPOINT_ESTIMATE_MMGBSA = "endpoint_estimate_mmgbsa"
    ENDPOINT_ESTIMATE_MMPBSA = "endpoint_estimate_mmpbsa"
    ELECTRONIC_STRUCTURE_ENERGY = "electronic_structure_energy"
    RELATIVE_BINDING_FREE_ENERGY = "relative_binding_free_energy"
    ABSOLUTE_BINDING_FREE_ENERGY = "absolute_binding_free_energy"
    EXPERIMENTAL_AFFINITY_KD = "experimental_affinity_kd"
    EXPERIMENTAL_AFFINITY_KI = "experimental_affinity_ki"
    EXPERIMENTAL_ASSAY_IC50 = "experimental_assay_ic50"
    EXPERIMENTAL_ASSOCIATION_KA = "experimental_association_ka"
    CONFORMATIONAL_STRAIN = "conformational_strain"
    CHEMINFORMATIC_DESCRIPTOR = "cheminformatic_descriptor"

    # Materials categories
    LATTICE_PARAMETER = "lattice_parameter"
    EQUILIBRIUM_VOLUME = "equilibrium_volume"
    BULK_MODULUS = "bulk_modulus"
    PRESSURE_DERIVATIVE = "pressure_derivative"
    EQUATION_OF_STATE_ENERGY = "equation_of_state_energy"
    COHESIVE_ENERGY = "cohesive_energy"
    FORMATION_ENERGY = "formation_energy"
    STANDARD_BINDING_FREE_ENERGY = "standard_binding_free_energy"


class UncertaintyType(str, Enum):
    """Typed classification of statistical or numerical uncertainty."""

    STANDARD_DEVIATION = "standard_deviation"
    STANDARD_ERROR_OF_MEAN = "standard_error_of_mean"
    CONFIDENCE_INTERVAL_95 = "confidence_interval_95"
    FIT_STANDARD_ERROR = "fit_standard_error"
    BOOTSTRAP_ERROR = "bootstrap_error"
    ANALYTICAL_BOUND = "analytical_bound"
    UNQUANTIFIED = "unquantified"


class UncertaintyRecord(BaseModel):
    """Machine-readable uncertainty specification."""

    uncertainty_type: UncertaintyType = Field(default=UncertaintyType.UNQUANTIFIED)
    value: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False, description="Numeric magnitude of the uncertainty")
    confidence_level: Optional[float] = Field(default=None, gt=0, lt=1, description="E.g. 0.95 for 95% CI")
    unquantified_sources: List[str] = Field(
        default_factory=list,
        description="Explicit list of unmodeled error sources (e.g. force-field bias, solvent model error)"
    )
    notes: Optional[str] = None


class ConditionsRecord(BaseModel):
    """Physical and experimental conditions under which the property applies."""

    temperature_k: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False, description="Temperature in Kelvin")
    pressure_bar: Optional[float] = Field(default=None, allow_inf_nan=False, description="Pressure in bar")
    ph: Optional[float] = Field(default=None, allow_inf_nan=False, description="pH when specified")
    solvent: Optional[str] = Field(default=None, description="Solvent description or vacuum")
    ionic_strength_molar: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    ensemble: Optional[str] = Field(default=None, description="E.g., NVT, NPT, NVE, or 0K static")
    standard_state: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class ValidationCheckResult(BaseModel):
    """Result of an individual numerical, structural, or convergence check."""

    check_name: str
    passed: bool
    threshold: Optional[str] = None
    observed_value: Optional[str] = None
    scope: str = Field(
        description="Explicit scope of what was checked (e.g. 'Birch-Murnaghan fit residual', 'no atomic clashes < 0.8 A')"
    )
    message: str


class TransformationRecord(BaseModel):
    """Audit of data transformations applied to an observation or computed value."""

    step: str
    from_units: Optional[str] = None
    to_units: Optional[str] = None
    formula_or_tool: str
    timestamp_utc: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class ScientificPropertyRecord(BaseModel):
    """Strictly typed machine-readable record for any scientific property."""

    property_id: str
    name: str
    entity_id: str
    entity_name: str
    entity_type: str = Field(description="'molecule', 'crystal', 'complex', etc.")
    category: PropertyCategory
    value: float = Field(allow_inf_nan=False)
    units: str
    uncertainty: UncertaintyRecord = Field(default_factory=UncertaintyRecord)
    conditions: ConditionsRecord = Field(default_factory=ConditionsRecord)
    method: str = Field(description="Exact engine, method level, and basis/potential used")
    evidence_state: EvidenceState
    provenance_id: str = Field(description="W3C PROV activity/entity identifier")
    transformations: List[TransformationRecord] = Field(default_factory=list)
    checks: List[ValidationCheckResult] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    origin: EvidenceOrigin = EvidenceOrigin.UNKNOWN_LEGACY
    claim_classification: ClaimClassification = ClaimClassification.UNVERIFIED_OR_INCONCLUSIVE
    validation_scope: str = "Unspecified legacy scope; not independently validated"
    source_ids: List[str] = Field(default_factory=list)
    benchmark_protocol_id: Optional[str] = None
    independent_review_id: Optional[str] = None

    @model_validator(mode="after")
    def guard_scientific_conflation(self) -> "ScientificPropertyRecord":
        """Enforces Section 2 integrity rules to prevent conflation of distinct evidence levels."""
        # Rule A: Docking scores or endpoint scores (MM/GBSA) cannot be claimed as experimentally corroborated
        if self.category in {
            PropertyCategory.DOCKING_SCORE,
            PropertyCategory.ENDPOINT_ESTIMATE_MMGBSA,
            PropertyCategory.ENDPOINT_ESTIMATE_MMPBSA,
            PropertyCategory.MOLECULAR_MECHANICS_ENERGY,
            PropertyCategory.CONFORMATIONAL_STRAIN,
        } and self.evidence_state == EvidenceState.EXPERIMENTALLY_CORROBORATED:
            raise ScientificIntegrityError(
                f"Integrity Violation: {self.category.value} cannot have evidence state "
                f"'{EvidenceState.EXPERIMENTALLY_CORROBORATED.value}'. A computational score is never an experimental measurement."
            )

        # Rule B: Experimental affinity cannot have method saying it was a simulation without being imported
        if self.category in {
            PropertyCategory.EXPERIMENTAL_AFFINITY_KD,
            PropertyCategory.EXPERIMENTAL_AFFINITY_KI,
            PropertyCategory.EXPERIMENTAL_ASSAY_IC50,
            PropertyCategory.EXPERIMENTAL_ASSOCIATION_KA,
        } and self.evidence_state in {
            EvidenceState.COMPUTED_RESULT,
            EvidenceState.NUMERICALLY_CHECKED_RESULT,
            EvidenceState.MODEL_PREDICTION,
        }:
            raise ScientificIntegrityError(
                f"Integrity Violation: Category {self.category.value} must not be labeled as "
                f"purely computed ({self.evidence_state.value}). Experimental assay measurements must be "
                f"'{EvidenceState.IMPORTED_OBSERVATION.value}' or '{EvidenceState.EXPERIMENTALLY_CORROBORATED.value}'."
            )

        # Rule C: Numerically checked result must contain at least one passed check
        if self.evidence_state == EvidenceState.NUMERICALLY_CHECKED_RESULT:
            if not self.checks or not all(c.passed for c in self.checks):
                raise ScientificIntegrityError(
                    f"Integrity Violation: Property {self.name} is marked as 'numerically_checked_result' "
                    "but has no passing validation checks registered."
                )

        if self.evidence_state == EvidenceState.BENCHMARK_QUALIFIED or self.claim_classification == ClaimClassification.VALIDATED_BENCHMARK_COMPARISON:
            if self.origin != EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION or not self.benchmark_protocol_id or not self.source_ids:
                raise ScientificIntegrityError("Integrity Violation: benchmark qualification requires an independent calculation, predeclared protocol, and reference sources.")
        if self.evidence_state == EvidenceState.EXPERIMENTALLY_CORROBORATED and not self.independent_review_id:
            raise ScientificIntegrityError("Integrity Violation: experimental corroboration requires independent evidence review.")
        if self.origin == EvidenceOrigin.IMPORTED_LITERATURE_RESULT and self.evidence_state not in {EvidenceState.IMPORTED_OBSERVATION, EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE}:
            raise ScientificIntegrityError("Integrity Violation: imported literature must not be promoted to an ACDL execution or validation.")
        affinity_units = {
            PropertyCategory.EXPERIMENTAL_AFFINITY_KD: {"M", "molar", "mol/L"},
            PropertyCategory.EXPERIMENTAL_AFFINITY_KI: {"M", "molar", "mol/L"},
            PropertyCategory.EXPERIMENTAL_ASSAY_IC50: {"M", "molar", "mol/L"},
            PropertyCategory.EXPERIMENTAL_ASSOCIATION_KA: {"M^-1", "1/M", "L/mol"},
        }
        if self.category in affinity_units and (self.units not in affinity_units[self.category] or self.value <= 0):
            raise ScientificIntegrityError("Integrity Violation: affinity/association constants require positive concentration or inverse concentration units.")

        return self


_EOS_CHECKS = frozenset({
    "eos_birch_murnaghan_fit_convergence", "mechanical_stability_b0_positive",
    "volume_minimum_interpolated", "birch_murnaghan_fit_r2",
})
_EOS_OBSERVABLES = dict.fromkeys(
    ("equilibrium_lattice_constant", "bulk_modulus", "equilibrium_volume"), _EOS_CHECKS
)

# All three EOS quantities derive from the same fitted minimum. Adaptive EOS
# uses the same checks on each grid. Its held-out residuals are descriptive.
_REQUIRED_DIAGNOSTICS = {
    "materials_eos": _EOS_OBSERVABLES,
    "adaptive_eos": _EOS_OBSERVABLES,
    "molecular_conformers": {
        "lowest_optimized_mmff94_potential_energy": frozenset({
            "mmff94_parameter_coverage", "geometry_optimization_convergence", "nonbonded_steric_clash_check",
        }),
    },
    "openmm_minimize": {
        "minimized_potential_energy": frozenset({
            "energy_monotonic_decrease", "energy_finite_and_stable", "unconstrained_rms_force_tolerance",
        }),
    },
    "openmm_md": {
        "production_mean_potential_energy": frozenset({
            "parameterized_system", "finite_reported_states", "bounded_temperature", "minimization_energy_decrease",
        }),
    },
}


def _require_diagnostics(label: str, required: frozenset[str], checks: List[ValidationCheckResult]) -> None:
    names = {check.check_name for check in checks}
    if len(names) != len(checks):
        raise ScientificIntegrityError(f"{label}: duplicate diagnostic names.")
    missing = required - names
    if missing:
        raise ScientificIntegrityError(f"{label}: missing required diagnostics: {', '.join(sorted(missing))}.")


def validate_calculation_claims(
    properties: List[ScientificPropertyRecord], checks: List[ValidationCheckResult],
    *, method_kind: Optional[str] = None, completed: bool = False,
) -> None:
    """Gate publication without changing how archived property records deserialize.

    The local methods supply numerical diagnostics only. Protocol, source and
    review identifiers cannot substitute for a reviewed comparison or assay.
    """
    required_by_observable = _REQUIRED_DIAGNOSTICS.get(method_kind, {})
    for prop in properties:
        if prop.evidence_state in {
            EvidenceState.BENCHMARK_QUALIFIED, EvidenceState.EXPERIMENTALLY_CORROBORATED
        } or prop.claim_classification == ClaimClassification.VALIDATED_BENCHMARK_COMPARISON:
            raise ScientificIntegrityError(
                f"{prop.name}: local calculation checks cannot establish benchmark or experimental support."
            )
        independent = prop.origin == EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION
        claimed_execution = prop.claim_classification == ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION
        if claimed_execution and not independent:
            raise ScientificIntegrityError(f"{prop.name}: execution claim conflicts with evidence origin.")
        # Predictions may have their own applicability checks. Only the numerical
        # badge asserts that the property's checks are those of this calculation.
        if prop.evidence_state == EvidenceState.NUMERICALLY_CHECKED_RESULT:
            if not (independent and claimed_execution):
                raise ScientificIntegrityError(f"{prop.name}: numerical checks require a local calculation.")
            if not checks or prop.checks != checks or not all(c.passed is True for c in checks):
                raise ScientificIntegrityError(f"{prop.name}: expected matching, passing run and property checks.")
            required = required_by_observable.get(prop.name)
            if required is None:
                raise ScientificIntegrityError(f"{prop.name}: no diagnostic policy for method {method_kind!r}.")
            _require_diagnostics(prop.name, required, checks)

    # A run can also appear as numerically checked in the UI by virtue of its
    # completed state, even when no property carries the badge.
    if completed:
        if not required_by_observable:
            raise ScientificIntegrityError(f"No diagnostic policy for completed method {method_kind!r}.")
        required = frozenset().union(*required_by_observable.values())
        _require_diagnostics(str(method_kind), required, checks)


def compute_pkd_from_kd(kd_molar: float) -> float:
    """Compute pKd = -log10(Kd in molar units).

    Requires Kd > 0 in molar units (M).
    Raises ScientificIntegrityError if Kd <= 0.
    """
    if not math.isfinite(kd_molar) or kd_molar <= 0:
        raise ScientificIntegrityError(f"Kd must be positive molar concentration, got {kd_molar} M")
    return -math.log10(kd_molar)


def compute_ki_from_ic50(ic50_molar: float, substrate_molar: Optional[float] = None, km_molar: Optional[float] = None, *, competitive_equilibrium_assumptions_satisfied: bool = False) -> float:
    """Cheng-Prusoff Ki for explicitly qualifying competitive equilibrium assays; not Kd."""
    if substrate_molar is None or km_molar is None:
        raise ScientificIntegrityError(
            "Section 2 Violation: Cheng-Prusoff Ki requires declared assay parameters "
            "(substrate concentration [S] and Km)."
        )
    if not competitive_equilibrium_assumptions_satisfied:
        raise ScientificIntegrityError("Cheng-Prusoff requires explicit competitive equilibrium assay assumptions; it does not universally estimate Kd.")
    if any(not math.isfinite(x) for x in (ic50_molar, substrate_molar, km_molar)) or ic50_molar <= 0 or km_molar <= 0 or substrate_molar < 0:
        raise ScientificIntegrityError("Cheng-Prusoff concentrations must be finite; IC50/Km positive; substrate nonnegative.")
    # Cheng-Prusoff for competitive inhibition: Ki = IC50 / (1 + [S]/Km)
    return ic50_molar / (1.0 + (substrate_molar / km_molar))


def check_ic50_to_kd_guard(ic50_molar: float, substrate_molar: Optional[float] = None, km_molar: Optional[float] = None, *, competitive_equilibrium_assumptions_satisfied: bool = False) -> float:
    """Deprecated compatibility name. Returns Ki, only with explicit qualifying assumptions."""
    return compute_ki_from_ic50(ic50_molar, substrate_molar, km_molar, competitive_equilibrium_assumptions_satisfied=competitive_equilibrium_assumptions_satisfied)


# Ideal gas constant in kcal / (mol * K)
R_GAS_CONSTANT_KCAL_MOL_K = 0.00198720425864083


def compute_standard_binding_free_energy(
    kd_molar: float,
    temperature_k: float = 298.15,
    standard_state: str = "1 M standard state, 1 atm",
    standard_concentration_molar: float = 1.0,
) -> tuple[float, str]:
    """Compute standard binding free energy Delta G_bind^0 = R * T * ln(Kd).

    Section 2 Requirement:
    Explicitly states standard state (1 M), temperature (K), sign convention (Delta G < 0 favorable),
    and exact unit conversion into kcal/mol.

    Returns:
        (delta_g_kcal_mol, convention_statement)
    """
    if not math.isfinite(kd_molar) or kd_molar <= 0:
        raise ScientificIntegrityError(f"Kd must be positive molar concentration, got {kd_molar} M")
    if not math.isfinite(temperature_k) or temperature_k <= 0:
        raise ScientificIntegrityError(f"Temperature must be positive Kelvin, got {temperature_k} K")

    if not math.isfinite(standard_concentration_molar) or standard_concentration_molar <= 0:
        raise ScientificIntegrityError("Standard concentration must be positive and finite.")
    delta_g = R_GAS_CONSTANT_KCAL_MOL_K * temperature_k * (math.log(kd_molar) - math.log(standard_concentration_molar))
    convention_statement = (
        f"Standard state: {standard_state}, C0={standard_concentration_molar:g} M; Temperature: {temperature_k:.2f} K; "
        "Sign convention: Delta G < 0 denotes spontaneous/favorable binding; Units: kcal/mol."
    )
    return delta_g, convention_statement


def compute_kd_from_standard_binding_free_energy(
    delta_g_kcal_mol: float,
    temperature_k: float = 298.15,
    standard_concentration_molar: float = 1.0,
) -> float:
    """Compute Kd in molar units from standard binding free energy Delta G_bind^0: Kd = exp(Delta G / (R * T))."""
    if not math.isfinite(temperature_k) or temperature_k <= 0:
        raise ScientificIntegrityError(f"Temperature must be positive Kelvin, got {temperature_k} K")
    if not math.isfinite(delta_g_kcal_mol) or not math.isfinite(standard_concentration_molar) or standard_concentration_molar <= 0:
        raise ScientificIntegrityError("Free energy and standard concentration must be finite; concentration positive.")
    try:
        kd = math.exp(delta_g_kcal_mol / (R_GAS_CONSTANT_KCAL_MOL_K * temperature_k) + math.log(standard_concentration_molar))
    except OverflowError as exc:
        raise ScientificIntegrityError("Kd overflows representable floating point range; use log Kd.") from exc
    if not math.isfinite(kd) or kd == 0:
        raise ScientificIntegrityError("Kd underflows/overflows representable range; use log Kd.")
    return kd
