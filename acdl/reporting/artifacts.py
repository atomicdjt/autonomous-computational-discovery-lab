"""Plots and tabular exports generated exclusively from executed results."""
import csv
import io
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from acdl.core.serialization import atomic_write


def scientific_artifacts(kind: str, result: dict, directory: Path) -> list[str]:
    names = []
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    if kind in {"materials_eos", "adaptive_eos"}:
        eos = result.get("final_result", result)
        x, y = eos["volumes"], eos["energies_ev"]
        fitted = eos.get("fitted_energies_ev", [])
        figure, axes = plt.subplots(2, 1, figsize=(7, 6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
        axes[0].scatter(x, y, label="Executed EMT samples", color="#237e77")
        if fitted:
            axes[0].plot(x, fitted, label="Birch–Murnaghan fit", color="#ad5737")
            axes[1].plot(x, np.array(y) - np.array(fitted), "o-")
        axes[0].set_ylabel("Energy (eV / primitive cell)")
        axes[0].set_title(f"{eos['element']} FCC · static ASE EMT")
        axes[0].legend()
        axes[1].set_ylabel("Residual (eV)")
        axes[1].set_xlabel("Volume (Å³ / primitive cell)")
        figure.tight_layout()
        names.extend(_save_figure(figure, directory, "eos"))
        rows = io.StringIO()
        writer = csv.writer(rows, lineterminator="\n")
        writer.writerow(["volume_ang3_per_primitive_cell", "energy_ev_per_primitive_cell", "fit_energy_ev"])
        writer.writerows(zip(x, y, fitted or [None] * len(x)))
        atomic_write(directory / "energy_volume.csv", rows.getvalue())
        names.append("energy_volume.csv")
        if eos.get("equilibrium_structure"):
            from ase import Atoms
            from ase.io import write
            structure = eos["equilibrium_structure"]
            atoms = Atoms(symbols=structure["symbols"], positions=structure["positions_angstrom"],
                cell=structure["cell_angstrom"], pbc=structure["pbc"])
            content = io.BytesIO()
            write(content, atoms, format="cif")
            atomic_write(directory / "equilibrium.cif", content.getvalue())
            names.append("equilibrium.cif")
    elif kind == "molecular_conformers":
        energies = result["conformer_energies_kcal"]
        if energies:
            figure, axes = plt.subplots(figsize=(7, 4))
            axes.bar(range(len(energies)), [e - min(energies) for e in energies], color="#237e77")
            axes.set(xlabel="Generated conformer index", ylabel="Relative MMFF94 potential energy (kcal/mol)", title=result["name"])
            figure.tight_layout()
            names.extend(_save_figure(figure, directory, "conformers"))
        for index, block in enumerate(result.get("conformer_mol_blocks", [])):
            name = f"conformer_{index}.sdf"
            atomic_write(directory / name, block + "\n$$$$\n")
            names.append(name)
        if result.get("conformer_mol_blocks"):
            atomic_write(directory / "ensemble.sdf", "\n$$$$\n".join(result["conformer_mol_blocks"]) + "\n$$$$\n")
            names.append("ensemble.sdf")
    elif kind == "openmm_md":
        samples = result["samples"]
        figure, axes = plt.subplots(2, 1, figsize=(7, 6), sharex=True)
        axes[0].plot([s["time_ps"] for s in samples], [s["potential_kj_mol"] for s in samples], color="#237e77")
        axes[0].set_ylabel("Potential energy (kJ/mol)")
        axes[0].set_title("OpenMM · bounded trajectory diagnostics")
        axes[1].plot([s["time_ps"] for s in samples], [s["temperature_k"] for s in samples], color="#ad5737")
        axes[1].axhline(result["protocol"]["temperature_k"], linestyle="--", color="#435060", label="Thermostat setpoint")
        axes[1].set(xlabel="Time (ps)", ylabel="Kinetic temperature (K)")
        axes[1].legend()
        figure.tight_layout()
        names.extend(_save_figure(figure, directory, "md_diagnostics"))
    return names


def _save_figure(figure, directory: Path, stem: str) -> list[str]:
    names = []
    for extension in ("svg", "png"):
        content = io.BytesIO()
        figure.savefig(content, format=extension, dpi=160, metadata={"Creator": "ACDL executed-result plot"} if extension == "svg" else {})
        name = f"{stem}.{extension}"
        atomic_write(directory / name, content.getvalue())
        names.append(name)
    plt.close(figure)
    return names
