# FCC copper equation of state

This example is a curated subset of a fresh ACDL CLI run using a seven-point, static 0 K ASE EMT FCC copper grid. The lattice-constant guess was 3.6 Å and the sampled strain range was ±5%. The exact typed request is in `request.json`; the sanitized software versions are in `software_environment.json`.

- Equilibrium lattice constant: 3.5901 Å
- Primitive-cell equilibrium volume: 11.5679 Å³
- Isotropic bulk modulus: 133.50 GPa
- Birch–Murnaghan fit R²: 0.999996
- Fit RMSE: 0.000087 eV

The CSV contains the executed energies and fitted energies. The plot shows the same grid and fit. The CIF records the relaxed FCC structure. The JSON result carries the typed calculation result, declared conditions, checks, and uncertainty notes. The original 58-file bundle passed local hash verification; `bundle_validation.json` records its digest and scope. Only this small subset is included here, and the absolute Python executable path was removed from the environment record. This is a model calculation, not an experimental measurement or benchmark qualification. The fit diagnostics do not quantify the physical error of EMT.
