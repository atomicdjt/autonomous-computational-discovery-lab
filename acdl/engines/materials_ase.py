"""ASE Effective Medium Theory (EMT) Materials Engine.

Section 11.3: 'A placeholder is not a simulation'.
Implements real FCC crystal construction, strain scanning, total energy evaluation
using ASE's native EMT calculator (requiring zero external binaries), Birch-Murnaghan
equation of state fitting, equilibrium lattice constant, minimum energy, and bulk modulus.
"""

import math
from typing import Any, Dict, List, Tuple
from pydantic import BaseModel, Field, model_validator

import numpy as np
from ase.build import bulk
from ase.calculators.emt import EMT
from ase.eos import EquationOfState
import ase.units as units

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


SUPPORTED_EMT_FCC_ELEMENTS = {"Al", "Cu", "Ag", "Au", "Ni", "Pd", "Pt"}
DEFAULT_FCC_LATTICE_GUESSES = {
    "Al": 4.05,
    "Cu": 3.61,
    "Ag": 4.09,
    "Au": 4.08,
    "Ni": 3.52,
    "Pd": 3.89,
    "Pt": 3.92,
}


class MaterialsEOSInput(BaseModel):
    """Input specification for crystal Equation of State calculation."""

    element: str = Field(default="Cu", description="Element symbol (Al, Cu, Ag, Au, Ni, Pd, Pt)")
    crystal_structure: str = Field(default="fcc", description="Lattice type (fcc)")
    lattice_constant_guess: float = Field(default=3.6, ge=2.0, le=6.0, allow_inf_nan=False, description="Initial lattice parameter guess in Angstroms")
    strain_range: float = Field(default=0.05, ge=0.005, le=0.15, allow_inf_nan=False, description="Lattice-parameter strain fraction, not volume strain")
    num_points: int = Field(default=7, ge=5, le=21, description="Number of volume sample points")

    @model_validator(mode="after")
    def validate_emt_applicability_domain(self) -> "MaterialsEOSInput":
        elem = self.element.strip().capitalize()
        self.element = elem
        if elem not in SUPPORTED_EMT_FCC_ELEMENTS:
            raise ValueError(
                f"Element '{elem}' is outside the applicability domain of ASE Effective Medium Theory (EMT). "
                f"Supported FCC metals are: {sorted(SUPPORTED_EMT_FCC_ELEMENTS)}. "
                "For other elements or periodic systems, use periodic DFT (Quantum ESPRESSO)."
            )
        if self.crystal_structure.strip().lower() != "fcc":
            raise ValueError(
                f"Crystal structure '{self.crystal_structure}' is unsupported by ASE EMT EOS calculator. "
                "EMT parameterization and primitive cell volume formula a0 = (4*V0)^(1/3) are strictly "
                "validated for face-centered cubic ('fcc') metals."
            )
        self.crystal_structure = "fcc"
        return self


class MaterialsEOSResult(BaseModel):
    """Rigorous scientific output of Equation of State calculation."""

    element: str
    crystal_structure: str
    volumes: List[float]
    energies_ev: List[float]
    equilibrium_volume_ang3: float
    equilibrium_energy_ev: float
    bulk_modulus_gpa: float
    equilibrium_lattice_constant_ang: float
    fit_r_squared: float
    fitted_energies_ev: List[float] = Field(default_factory=list)
    fit_diagnostics: Dict[str, Any] = Field(default_factory=dict)
    equilibrium_structure: Dict[str, Any] = Field(default_factory=dict)
    input_deck_verbatim: str
    input_deck_sha256: str
    checks: List[ValidationCheckResult] = Field(default_factory=list)
    property_records: List[ScientificPropertyRecord] = Field(default_factory=list)


class ASEMaterialsEngine(BaseEngineAdapter):
    """Real runnable materials engine using ASE with EMT calculator."""

    def __init__(self):
        super().__init__(
            name="ase_emt",
            display_name="ASE EMT Atomistic Engine",
            license_info="LGPL-2.1+",
        )

    def discover_status(self) -> EngineMetadata:
        try:
            import ase
            return EngineMetadata(
                name=self.name,
                display_name=self.display_name,
                version=ase.__version__,
                status=EngineStatus.AVAILABLE,
                capabilities=[
                    EngineCapability.CRYSTAL_EOS,
                    EngineCapability.CRYSTAL_GEOMETRY_OPTIMIZATION,
                ],
                license=self.license_info,
                missing_prerequisites=[],
                setup_guidance="ASE EMT is self-contained and ready.",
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
                missing_prerequisites=["ase"],
                setup_guidance="Install ase using: uv pip install ase",
                smoke_check_passed=False,
            )

    def run_smoke_check(self) -> ValidationCheckResult:
        """Executes minimal known-answer Cu FCC EOS calculation."""
        try:
            res = self.calculate_equation_of_state(
                MaterialsEOSInput(element="Cu", crystal_structure="fcc", lattice_constant_guess=3.6, num_points=7),
                run_id="smoke_check"
            )
            # Known physical ranges for EMT Cu:
            # a0 ~ 3.58 - 3.62 A, B0 ~ 125 - 145 GPa
            a0_ok = 3.55 <= res.equilibrium_lattice_constant_ang <= 3.65
            b0_ok = 120.0 <= res.bulk_modulus_gpa <= 150.0
            r2_ok = res.fit_r_squared > 0.999

            passed = a0_ok and b0_ok and r2_ok
            return ValidationCheckResult(
                check_name="ase_emt_cu_smoke_check",
                passed=passed,
                threshold="3.55 <= a0 <= 3.65 A, 120 <= B0 <= 150 GPa, R2 > 0.999",
                observed_value=f"a0={res.equilibrium_lattice_constant_ang:.4f} A, B0={res.bulk_modulus_gpa:.2f} GPa, R2={res.fit_r_squared:.5f}",
                scope="ASE EMT Cu known-answer EOS benchmark",
                message="ASE EMT successfully reproduced FCC Cu EOS benchmark." if passed else "ASE EMT smoke check out of expected physical bounds.",
            )
        except Exception as e:
            return ValidationCheckResult(
                check_name="ase_emt_cu_smoke_check",
                passed=False,
                scope="ASE EMT Cu known-answer EOS benchmark",
                message=f"Smoke check raised exception: {str(e)}",
            )

    def calculate_equation_of_state(self, spec: MaterialsEOSInput, run_id: str) -> MaterialsEOSResult:
        """Runs real FCC crystal volume scan and Birch-Murnaghan EOS fit."""
        # Generate verbatim input deck for reproducibility
        verbatim_deck = (
            f"# ASE EMT Equation of State Calculation\n"
            f"# Element: {spec.element}, Structure: {spec.crystal_structure}\n"
            f"# Lattice Guess: {spec.lattice_constant_guess} A, Strain: +/-{spec.strain_range}\n"
            f"# Points: {spec.num_points}\n"
            f"from ase.build import bulk\n"
            f"from ase.calculators.emt import EMT\n"
            f"from ase.eos import EquationOfState\n"
            f"from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput\n"
            f"spec = MaterialsEOSInput.model_validate({spec.model_dump()!r})\n"
            f"result = ASEMaterialsEngine().calculate_equation_of_state(spec, run_id='typed_replay')\n"
            f"print(result.model_dump_json())\n"
        )
        deck_hash = hash_content_sha256(verbatim_deck)

        strains = np.linspace(1.0 - spec.strain_range, 1.0 + spec.strain_range, spec.num_points)
        volumes: List[float] = []
        energies: List[float] = []

        for s in strains:
            a_cur = spec.lattice_constant_guess * s
            atoms = bulk(spec.element, spec.crystal_structure, a=a_cur)
            atoms.calc = EMT()
            vol = float(atoms.get_volume())
            e = float(atoms.get_potential_energy())
            volumes.append(vol)
            energies.append(e)

        # Fit Birch-Murnaghan Equation of State
        eos = EquationOfState(volumes, energies, eos="birchmurnaghan")
        fit_converged = True
        fit_error_msg = ""
        try:
            v0, e0, b0 = eos.fit()
            # ASE bulk modulus is in eV/Angstrom^3. Convert to GPa:
            # 1 eV / Angstrom^3 = 160.21766208 GPa
            b0_gpa = float(b0 / units.kJ * 1.0e24)
            # In primitive FCC unit cell, volume V = a^3 / 4. Therefore a_0 = (4 * V_0)^(1/3)
            a0 = float((4.0 * v0) ** (1.0 / 3.0))
            # Calculate R^2 and sensitivity. These diagnose numerical fitting;
            # they do not estimate EMT model discrepancy or experimental error.
            fitted_energies = [float(eos.func(v, *eos.eos_parameters)) for v in volumes]
            ss_res = sum((y - y_fit) ** 2 for y, y_fit in zip(energies, fitted_energies))
            mean_y = sum(energies) / len(energies)
            ss_tot = sum((y - mean_y) ** 2 for y in energies)
            r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
            alternative_fits: Dict[str, Dict[str, float | str]] = {}
            for eos_name in ("birch", "murnaghan", "vinet"):
                try:
                    alt = EquationOfState(volumes, energies, eos=eos_name)
                    alt_v0, _, alt_b0 = alt.fit()
                    alternative_fits[eos_name] = {
                        "v0_ang3": float(alt_v0),
                        "a0_ang": float((4.0 * alt_v0) ** (1.0 / 3.0)),
                        "b0_gpa": float(alt_b0 / units.kJ * 1.0e24),
                    }
                except Exception as alt_error:
                    alternative_fits[eos_name] = {"error": str(alt_error)}
            valid_alts = [v for v in alternative_fits.values() if "error" not in v]
            a0_spread = max([a0, *[float(v["a0_ang"]) for v in valid_alts]]) - min([a0, *[float(v["a0_ang"]) for v in valid_alts]])
            b0_spread = max([b0_gpa, *[float(v["b0_gpa"]) for v in valid_alts]]) - min([b0_gpa, *[float(v["b0_gpa"]) for v in valid_alts]])
            fit_diagnostics = {
                "primary_eos": "birchmurnaghan",
                "residuals_ev": [y - y_fit for y, y_fit in zip(energies, fitted_energies)],
                "rmse_ev": math.sqrt(ss_res / len(energies)),
                "alternative_eos": alternative_fits,
                "eos_form_a0_spread_ang": a0_spread,
                "eos_form_b0_spread_gpa": b0_spread,
                "interpretation": "EOS-form sensitivity only; statistical and physical-model uncertainty are not quantified.",
            }
        except Exception as fit_err:
            fit_converged = False
            fit_error_msg = str(fit_err)
            v0, e0, b0, b0_gpa, a0, r_squared = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
            fitted_energies = []
            fit_diagnostics = {"primary_eos": "birchmurnaghan", "error": fit_error_msg}

        # Perform numerical checks
        checks: List[ValidationCheckResult] = []

        # Check 0: Fitting convergence
        c0 = ValidationCheckResult(
            check_name="eos_birch_murnaghan_fit_convergence",
            passed=fit_converged,
            threshold="Birch-Murnaghan non-linear fit converged without error",
            observed_value="Fit converged" if fit_converged else f"Error: {fit_error_msg}",
            scope="Non-linear least squares fit convergence",
            message="Birch-Murnaghan equation of state parameter optimization converged." if fit_converged else f"EOS fit did not converge: {fit_error_msg}",
        )
        checks.append(c0)

        # Check 1: Bulk modulus must be positive (mechanical stability)
        c1 = ValidationCheckResult(
            check_name="mechanical_stability_b0_positive",
            passed=fit_converged and (b0_gpa > 0.0),
            threshold="B0 > 0.0 GPa",
            observed_value=f"B0 = {b0_gpa:.2f} GPa",
            scope="Positive isotropic curvature near the EOS minimum; not a complete elastic/Born stability test",
            message="Positive EOS curvature observed." if (fit_converged and b0_gpa > 0) else "Non-positive EOS curvature or fit failure.",
        )
        checks.append(c1)

        # Check 2: Minimum volume must be strictly inside the sampled volume range (no unphysical extrapolation)
        min_v_sampled = min(volumes)
        max_v_sampled = max(volumes)
        v_in_range = fit_converged and (min_v_sampled < v0 < max_v_sampled) and 0 < int(np.argmin(energies)) < len(energies) - 1
        c2 = ValidationCheckResult(
            check_name="volume_minimum_interpolated",
            passed=v_in_range,
            threshold=f"{min_v_sampled:.2f} <= V0 <= {max_v_sampled:.2f} A^3",
            observed_value=f"V0 = {v0:.4f} A^3",
            scope="Volume sampling bracket bounds",
            message="Minimum energy volume is bracketed inside sampling range." if v_in_range else "Minimum volume extrapolated outside sampling range or fit failed.",
        )
        checks.append(c2)

        # Check 3: Fit quality R^2 >= 0.99
        c3 = ValidationCheckResult(
            check_name="birch_murnaghan_fit_r2",
            passed=fit_converged and (r_squared >= 0.99),
            threshold="R^2 >= 0.99",
            observed_value=f"R^2 = {r_squared:.6f}",
            scope="Birch-Murnaghan non-linear equation of state fit quality",
            message="EOS curve is well described over the sampled grid." if (fit_converged and r_squared >= 0.99) else "Poor EOS fit residual or fit failed.",
        )
        checks.append(c3)

        # Determine evidence state
        all_passed = all(c.passed for c in checks)
        evidence_state = EvidenceState.NUMERICALLY_CHECKED_RESULT if all_passed else EvidenceState.UNRESOLVED_FAILED_INCONCLUSIVE
        structure = {}
        if fit_converged and a0 > 0 and math.isfinite(a0):
            conventional = bulk(spec.element, "fcc", a=a0, cubic=True)
            structure = {"cell_angstrom": conventional.cell.array.tolist(), "positions_angstrom": conventional.positions.tolist(),
                "symbols": conventional.get_chemical_symbols(), "pbc": conventional.pbc.tolist(),
                "cell_convention": "Conventional cubic FCC cell; EOS sampled the one-atom primitive cell"}

        # Build scientific property records
        prop_records: List[ScientificPropertyRecord] = [
            ScientificPropertyRecord(
                property_id=f"prop_a0_{run_id}",
                name="equilibrium_lattice_constant",
                entity_id=f"{spec.element}_{spec.crystal_structure}",
                entity_name=f"{spec.element} ({spec.crystal_structure.upper()})",
                entity_type="crystal",
                category=PropertyCategory.LATTICE_PARAMETER,
                value=round(a0, 4),
                units="angstrom",
                uncertainty=UncertaintyRecord(
                    uncertainty_type=UncertaintyType.UNQUANTIFIED,
                    unquantified_sources=["Effective Medium Theory potential approximation", "Zero-Kelvin static lattice (no phonons)"],
                    notes=f"EOS-form a0 spread: {fit_diagnostics.get('eos_form_a0_spread_ang', float('nan')):.6g} angstrom; this is sensitivity, not an error bar.",
                ),
                conditions=ConditionsRecord(
                    temperature_k=0.0,
                    pressure_bar=0.0,
                    ensemble="0K_static_crystal",
                ),
                method="ASE-EMT Birch-Murnaghan EOS",
                evidence_state=evidence_state,
                provenance_id=f"activity_eos_{run_id}",
                checks=checks,
                metadata={"formula": "a0 = (4 * V0)^(1/3) for FCC"},
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Numerical EOS checks for this EMT grid only",
            ),
            ScientificPropertyRecord(
                property_id=f"prop_b0_{run_id}",
                name="bulk_modulus",
                entity_id=f"{spec.element}_{spec.crystal_structure}",
                entity_name=f"{spec.element} ({spec.crystal_structure.upper()})",
                entity_type="crystal",
                category=PropertyCategory.BULK_MODULUS,
                value=round(b0_gpa, 2),
                units="GPa",
                uncertainty=UncertaintyRecord(
                    uncertainty_type=UncertaintyType.UNQUANTIFIED,
                    unquantified_sources=["Effective Medium Theory semiempirical approximation"],
                    notes=f"EOS-form B0 spread: {fit_diagnostics.get('eos_form_b0_spread_gpa', float('nan')):.6g} GPa; this is sensitivity, not an error bar.",
                ),
                conditions=ConditionsRecord(
                    temperature_k=0.0,
                    pressure_bar=0.0,
                    ensemble="0K_static_crystal",
                ),
                method="ASE-EMT Birch-Murnaghan EOS",
                evidence_state=evidence_state,
                provenance_id=f"activity_eos_{run_id}",
                checks=checks,
                metadata={"b0_eV_per_ang3": b0},
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Numerical EOS checks for this EMT grid only",
            ),
            ScientificPropertyRecord(
                property_id=f"prop_v0_{run_id}",
                name="equilibrium_volume",
                entity_id=f"{spec.element}_{spec.crystal_structure}",
                entity_name=f"{spec.element} ({spec.crystal_structure.upper()})",
                entity_type="crystal",
                category=PropertyCategory.EQUILIBRIUM_VOLUME,
                value=round(v0, 4),
                units="angstrom^3",
                uncertainty=UncertaintyRecord(
                    uncertainty_type=UncertaintyType.UNQUANTIFIED,
                    unquantified_sources=["EOS model-form sensitivity", "EMT model discrepancy"],
                ),
                conditions=ConditionsRecord(temperature_k=0.0, pressure_bar=0.0),
                method="ASE-EMT Birch-Murnaghan EOS",
                evidence_state=evidence_state,
                provenance_id=f"activity_eos_{run_id}",
                checks=checks,
                origin=EvidenceOrigin.INDEPENDENTLY_EXECUTED_CALCULATION,
                claim_classification=ClaimClassification.INDEPENDENTLY_EXECUTED_CALCULATION,
                validation_scope="Numerical EOS checks for this EMT grid only",
            ),
        ]

        return MaterialsEOSResult(
            element=spec.element,
            crystal_structure=spec.crystal_structure,
            volumes=volumes,
            energies_ev=energies,
            equilibrium_volume_ang3=v0,
            equilibrium_energy_ev=e0,
            bulk_modulus_gpa=b0_gpa,
            equilibrium_lattice_constant_ang=a0,
            fit_r_squared=r_squared,
            fitted_energies_ev=fitted_energies,
            fit_diagnostics=fit_diagnostics,
            equilibrium_structure=structure,
            input_deck_verbatim=verbatim_deck,
            input_deck_sha256=deck_hash,
            checks=checks,
            property_records=prop_records,
        )
    EvidenceOrigin,
