# Local acceptance summary

Tested on Windows 10 build 19045 with CPython 3.13.15 and uv 0.12.6, using the committed `uv.lock` for the release-copy rerun.

The focused claim-gate, required-diagnostics, and connector checks passed **29 tests**. The full local suite passed **146 tests**, with one Starlette TestClient/httpx deprecation warning and no skips. The correctness-focused Ruff checks passed. Commands were `uv sync --locked --extra dev`, `uv run python -m pytest -q tests/test_claim_gate.py tests/test_required_diagnostics.py tests/test_connectors.py`, `uv run python -m pytest -q -ra`, and `uv run python -m ruff check --select E9,F63,F7,F82 acdl tests tools`.

The [copper example](../demonstrations/copper_eos/README.md) came from `uv run python -m acdl.cli materials run --element Cu --lattice-guess 3.6 --workspace <fresh-workspace>`. It completed, and the resulting 58-file bundle passed `uv run python -m acdl.cli bundle verify <bundle.zip>` with all hashes matched. The seven-point static 0 K ASE EMT FCC calculation reported an equilibrium lattice constant of 3.5901 Å, isotropic bulk modulus of 133.50 GPa, primitive-cell volume of 11.5679 Å³, fit R² of 0.999996, and fit RMSE of 0.000087 eV. These diagnostics assess fit behavior under the declared EMT model. They do not quantify physical error or establish agreement with experiment.

Adaptive EOS was also run through the CLI. Four required EOS diagnostics passed on all three grids. Its held-out residual RMSE was 9.84285 × 10⁻⁶ eV. OpenMM minimization reached the declared RMS-force tolerance on the Reference platform for the alanine-dipeptide example.

These are local software and model checks. No wet-lab experiment, independent physical benchmark qualification, or cross-platform bitwise replay is claimed by this summary. The first published `main` commit passed the [GitHub Actions run](https://github.com/atomicdjt/autonomous-computational-discovery-lab/actions/runs/49010216625): both Ubuntu and Windows light-suite jobs passed. The manually dispatched Windows scientific-integration job was not run.
