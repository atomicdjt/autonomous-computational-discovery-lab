"""Bounded diagnostic-directed EMT grid refinement with held-out checks."""
from typing import Any

import numpy as np
from ase.build import bulk
from ase.calculators.emt import EMT
from ase.eos import EquationOfState

from acdl.engines.materials_ase import ASEMaterialsEngine, MaterialsEOSInput


def adaptive_eos(parameters: dict, run_id: str) -> dict[str, Any]:
    spec = MaterialsEOSInput.model_validate(parameters)
    engine = ASEMaterialsEngine()
    history = []
    result = None
    # Fixed validation offsets are declared before fitting. They are never
    # added to a fit or used to choose the next sampling grid.
    heldout_offsets = [-0.023, -0.007, 0.011, 0.027]
    for iteration in range(3):
        result = engine.calculate_equation_of_state(spec, f"{run_id}_iteration_{iteration}")
        bracketed = next(c.passed for c in result.checks if c.check_name == "volume_minimum_interpolated")
        history.append({"iteration": iteration, "input": spec.model_dump(), "result": result.model_dump(mode="json"),
            "decision": "Refine around the fitted minimum" if bracketed else "Move grid center toward the lowest executed grid energy"})
        if iteration == 2:
            break
        center = result.equilibrium_lattice_constant_ang if bracketed else (4 * result.volumes[int(np.argmin(result.energies_ev))]) ** (1 / 3)
        if not 2 <= center <= 6:
            break
        spec = spec.model_copy(update={"lattice_constant_guess": center, "strain_range": max(0.015, spec.strain_range * 0.6), "num_points": 9})
    fit = EquationOfState(result.volumes, result.energies_ev, eos="birchmurnaghan")
    fit.fit()
    heldout = []
    for offset in heldout_offsets:
        a = result.equilibrium_lattice_constant_ang * (1 + offset)
        atoms = bulk(spec.element, "fcc", a=a)
        atoms.calc = EMT()
        volume, energy = float(atoms.get_volume()), float(atoms.get_potential_energy())
        predicted = float(fit.func(volume, *fit.eos_parameters))
        heldout.append({"lattice_ang": a, "volume_ang3": volume, "executed_energy_ev": energy,
            "fit_energy_ev": predicted, "residual_ev": energy - predicted,
            "inside_fit_grid": min(result.volumes) <= volume <= max(result.volumes)})
    return {"strategy": "Deterministic coarse-to-refined grid heuristic, max 3 grids; not Bayesian optimality",
        "selection_objective": "Bracket a static EMT minimum and reduce EOS fit sensitivity",
        "heldout_policy": "Four predeclared offsets excluded from every fit and adaptive decision; extrapolated points explicitly flagged",
        "iterations": history, "heldout": heldout,
        "heldout_rmse_ev": float(np.sqrt(np.mean([h["residual_ev"] ** 2 for h in heldout]))),
        "baseline_b0_gpa": history[0]["result"]["bulk_modulus_gpa"],
        "final_result": result.model_dump(mode="json"), "property_records": [p.model_dump(mode="json") for p in result.property_records],
        "checks": [c.model_dump(mode="json") for c in result.checks]}
