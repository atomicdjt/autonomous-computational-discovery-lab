# Autonomous Computational Discovery Lab

ACDL 0.2 is a local, evidence-led scientific workbench. It runs bounded ASE/EMT FCC equation-of-state calculations, RDKit conformer/descriptor calculations, and OpenMM minimization or short dynamics. A SQLite ledger stores jobs, stage attempts, checks, source snapshots and immutable outcome records. The CLI and loopback UI use the same execution service. Each accepted outcome has a verified ZIP with inputs, code snapshot, environment, logs, actual data and plots, provenance, and a typed replay request.

**Scientific scope:** These are calculations under declared models. A successful job or passing numerical check does not establish experimental accuracy, binding affinity, equilibrated molecular dynamics, or wet-lab confirmation. MDForge Bromantane–CB[7] is a corrected **imported literature case**; ACDL has not reproduced its host–guest binding free energy. See [scientific audit](docs/audits/SCIENTIFIC_INTEGRITY_AUDIT.md) and [feature status](docs/FEATURE_IMPLEMENTATION_MATRIX.md).

## Start on Windows

Python 3.13 and [uv](https://docs.astral.sh/uv/) are the tested setup. From this repository root in PowerShell:

```powershell
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-py313.lock
uv pip install --python .venv\Scripts\python.exe --no-deps -e .
.venv\Scripts\python.exe -m acdl.cli status
.venv\Scripts\python.exe -m acdl.cli serve --workspace demonstrations --port 8765
```

Open **http://127.0.0.1:8765/** in a browser. The server binds to loopback and uses a per-process token for state-changing requests. The app is local-only; do not expose it through a proxy. `Ctrl+C` stops it. A different `--workspace` points to a different persistent ledger and bundles directory. Source retrieval needs network access for first fetch; cached snapshots work offline. The tested host is Windows 10 with Python 3.13.15 and the package versions in `requirements-py313.lock`. Other operating systems and hardware require verification. No API key or paid service is needed for the local methods.

## CLI examples

```powershell
.venv\Scripts\python.exe -m acdl.cli materials run --element Cu --lattice-guess 3.6 --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli materials adaptive --element Cu --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli molecular run --name Aspirin --smiles "CC(=O)Oc1ccccc1C(=O)O" --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli molecular md --steps 100 --equilibration 100 --platform Reference --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli sources fetch pubchem 2244 --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli molecular from-source --provider pubchem --id 2244 --name Aspirin --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli jobs list --workspace demonstrations
.venv\Scripts\python.exe -m acdl.cli benchmark mdforge
.venv\Scripts\python.exe -m acdl.cli wetlab status
```

Use `--help` on a command for exact arguments. `sources fetch` accepts provider-specific exact IDs from ten fixed official endpoints. A first fetch records raw response bytes, SHA-256, URL, date and parsed identity. Use `--offline` with an existing cache; live availability is recorded per observed source. The PubChem and ChEMBL molecule path additionally checks the source structure against its InChIKey before submitting a local RDKit job.

Jobs can be listed, inspected, paused, cancelled and explicitly resumed. Submitting an identical typed request is idempotent; `--rerun` creates a new revision. An expired lease held by a dead process becomes **paused** and needs an explicit resume. Incomplete computations restart their stage; verified completed compute stages can be reused. Resource limits are enforced by the parent process with wall-time, sampled memory/disk and bounded local CPU thread settings. These limits are a safety budget, not a hardened OS sandbox.

## Verify and replay

```powershell
.venv\Scripts\python.exe -m acdl.cli bundle verify demonstrations\bundles\<bundle-name>.zip
.venv\Scripts\python.exe -m acdl.cli jobs replay --request C:\path\to\verified\replay_request.json --workspace C:\path\to\fresh-workspace
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check --select E9,F63,F7,F82 acdl tests tools
```

Verify a bundle before manually extracting it. Replay reads the typed JSON request through the allowlisted execution service; it never executes scripts from the ZIP. Numerical equality across platforms is not promised. OpenMM binary checkpoints require a compatible platform and environment; its XML state is portable state, without a bit-identical random-stream guarantee. Historical pre-takeover bundles remain archived for audit and may pass hash verification while containing scientifically superseded labels.

The [architecture](docs/ARCHITECTURE.md), [traceability matrix](docs/SPEC_TRACEABILITY_MATRIX.md), [evidence policy](docs/REPRODUCIBILITY_AND_EVIDENCE_POLICY.md), and [acceptance summary](docs/ACCEPTANCE.md) describe the tested scope and current limitations. The curated [copper example](demonstrations/copper_eos/README.md) includes a small set of real calculation outputs without local ledgers or bundle archives.

![ASE EMT copper equation-of-state fit](demonstrations/copper_eos/eos.png)
