# Architecture and trust boundaries

## Executed flow

```text
Scientist CLI / loopback FastAPI UI
       │ typed Pydantic JobRequest, explicit zero-spend local policy
       ▼
ExecutionService → SQLite WAL ledger (projects, jobs, events, attempts, outcomes)
       │ exclusive active claim, owner/lease, immutable request identity
       ▼
Bounded local subprocess (acdl.worker; registered methods only)
       │ ASE/EMT, RDKit, OpenMM; atomic result and artifact envelope
       ▼
Parent checks hashes, scientific records, provenance and code identity
       ▼
Immutable unique ZIP → SHA-256 verification → atomic outcome commit
```

`acdl/domain.py` declares research projects, candidates, methods and job limits. `acdl/service.py` validates method parameters, policy and environment, creates the plan, claims work, supervises a subprocess and publishes a result. `acdl/core/storage.py` keeps event and attempt history in SQLite with WAL, foreign keys and constraints. A dead owner's expired lease becomes paused; only an explicit resume proceeds. The parent can reuse an already completed, hash-checked compute stage. It cannot silently steal a live worker, and a terminal outcome cannot be rewritten. A request with changed code/dependency identity is blocked or fails publication; submit a new revision.

`acdl/worker.py` dispatches only five registered local methods. Materials use `acdl/engines/materials_ase.py`; molecular conformers use `acdl/engines/molecular_rdkit.py`; OpenMM minimization and MD use separate modules; deterministic adaptive EMT grids use `acdl/workflows/adaptive_eos.py`. `acdl/reporting/artifacts.py` plots actual result arrays and exports PDB/CIF/SDF/CSV as applicable. Method decks are procedural source snapshots; the actual worker command, typed request and environment are separately retained. No user-provided shell command is executed.

`acdl/connectors/public_data.py` allows exact identifiers against fixed HTTPS endpoints. It stores raw response bytes, response hash, retrieval time, URL and normalized record. API failures, missing cache and auth/rate limits are explicit. Only PubChem and ChEMBL currently flow from retrieved structure through an InChIKey check to an RDKit job; the other adapters retrieve metadata/records. Availability is observed per source. Optional external engines remain typed blocked capabilities until installed, configured and run end to end.

`acdl/core/evidence.py` records origin, claim classification, method, conditions, uncertainty and check scope separately. `acdl/core/provenance.py` constructs PROV-JSON entities/activities/agents with reference and chronology checks. `acdl/core/bundle.py` writes unique manifests and verifies archive size, membership, paths, hashes and PROV structure before acceptance. A self-contained hash proves internal consistency, not who authored the bundle. `acdl/ui/app.py` serves the same ledger through Jinja templates and local CSS/JS, including plots and projected coordinates from actual saved results.

## Boundaries and limitations

- **Local UI:** The CLI binds FastAPI to `127.0.0.1`. Mutation endpoints require a random per-process token and reject cross-origin requests. This is suitable for one trusted local user, not multi-user or remote deployment. No authentication provider is configured.
- **Worker isolation:** The worker is a separate process with a parent liveness watcher. The parent samples wall time, RSS and disk use and limits thread env vars; a short overshoot can occur between samples. This is not an OS/container sandbox. PDB, SMILES and source data are still untrusted and receive length/type/domain checks.
- **Archive and source content:** ZIP members are never automatically extracted or executed; typed replay requires manual verification/extraction. Fixed source destinations and exact IDs prevent arbitrary URL requests. API response schema and ID are checked, but external records remain imported claims.
- **Scientific models:** EMT is a static empirical potential for the seven supported FCC elements. RDKit MMFF94 may be unavailable for a graph. OpenMM accepts only its bundled Amber14 residue templates; no ligand parameters are invented. Short MD is a stability demonstration and checkpoint, without equilibrium or free-energy inference.
- **Evidence custody:** SQLite and ZIP checksums are local integrity controls. There is no independently trusted signature, external archival service or wet-lab custody verification. Legacy bundles are accepted for historical inspection with their original scientific labels marked superseded.

## Migration and restore

Schema `user_version=1` is initialized transactionally. Keep `.acdl/ledger.sqlite3` together with its WAL/SHM files when copying a live workspace, or stop ACDL and copy the complete `.acdl` directory plus `bundles`. There is no automatic historical-bundle import into the ledger; the old ZIPs remain separately verifiable. Restore from a consistent workspace snapshot, then run `jobs list`, `bundle verify` on representative archives, and explicit resume only for paused jobs. A newer database schema stops on an older binary rather than being downgraded.
