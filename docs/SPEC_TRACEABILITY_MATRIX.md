# Specification traceability — original 13 sections and takeover directive

The user's request adopted the attached takeover directive for engineering work. The original creation prompt remains the product specification. The handoff report and expert analysis are historical evidence to verify, not authorities for scientific facts. `VERIFIED` below is bounded to executable local evidence; `PARTIAL` and `BLOCKED` are explicit. See [feature matrix](FEATURE_IMPLEMENTATION_MATRIX.md) and [acceptance](ACCEPTANCE.md).

| Original section | Requirement interpreted for this checkout | Implementation / verification | Status |
|---|---|---|---|
| 1 Mission and assumptions | Local scientific discovery with honest capability | Shared typed service, local CPU methods, research records, known model boundaries | PARTIAL: no broad autonomous scientific discovery |
| 2 Claims and evidence vocabulary | Distinguish calculations, models, benchmarks, experiment | Orthogonal origin/classification/scope/uncertainty; guard transitions; thermodynamic unit tests | VERIFIED for local representation; no empirical calibration |
| 3 Literature, data and connectors | Traceable retrieval with source identity and lawfulness | Ten fixed endpoint contracts; live PubChem/ChEMBL and source bytes; offline/429/schema tests | PARTIAL: eight not all live probed; no broad research synthesis |
| 4 Engines and interoperability | Real supported engines, explicit blocked integrations | ASE/RDKit/OpenMM actual execution; 11 unverified optional adapters blocked | PARTIAL: no additional electronic-structure/HPC engine |
| 5 Molecular discovery | Identity-aware conformers, force fields, dynamics and constraints | Aspirin/charged/stereo/invalid/metal cases; MMFF guard; OpenMM real trajectory | PARTIAL: no binding, docking or free-energy workflow |
| 6 Materials workflow | Structure/EOS and useful comparisons | Seven FCC EMT runs; alternative EOS fits, residuals, CIF, adaptive held-out checks | PARTIAL: no DFT or independent physical benchmark |
| 7 Autonomous orchestration and human control | Durable bounded jobs, safe policy, recovery | WAL ledger, claims/leases, subprocess limits, pause/cancel/resume, revision, diagnostic next actions | PARTIAL: queue lacks automatic drain/multi-host scheduler |
| 8 Provenance and reproducibility | Complete source/engine/artifact chain and replay | Standard PROV parser, immutable ZIP checks, typed fresh replay with equal Cu result | VERIFIED for local procedural replay; no signature/cross-platform bit identity |
| 9 Benchmarking and wet lab | Accurate MDForge record and real experiment gate | v2 source audit, unsupported accuracy removed, source-origin guard, submissions awaiting review | PARTIAL MDForge import; BLOCKED wet-lab and independent FMTA reproduction |
| 10 Product experience | Usable scientist-first local workspace | Loopback Jinja UI, actual plots/3D projection, full project→job→archive API test, browser screenshots | VERIFIED for one local user; no remote/multi-user service |
| 11 Implementation and delivery | Tests, packaging, docs, maintenance | Python 3.13 lock, UI package data, CI workflow, implementation log, acceptance outputs | PARTIAL until clean-host/CI execution |
| 12 Completion criteria | Demonstrated functional workflow and scientific truth | 61 original baseline; expanded suite; seven-element acceptance and replay; limitations documented | PARTIAL: original broad scientific/experimental criteria unmet |
| 13 Final report | Verifiable results and unsatisfied items | README, audits, matrices, acceptance and final user report | VERIFIED as documentation deliverable |

| Takeover sections | Evidence of execution and remaining limit |
|---|---|
| 0–2 Baseline, integrity and contradictions | Git/history/spec/dependencies inspected; baseline captured before edits; MDForge and other inflated claims corrected in audit and tests. |
| 3–4 Architecture and P0 durability | Shared CLI/UI service, transactional ledger, owner claims, atomic stage envelope, actual crash/recovery test. Hard OS isolation remains partial. |
| 5 Scientific corrections | Seven EMT metals; RDKit molecule edge cases; OpenMM minimization/MD. No independently calculated Bromantane–CB[7] affinity. |
| 6 Public sources | Ten exact-ID read-only adapters; two live observed, other eight adapter contracts tested offline only. |
| 7 Research intelligence | Project/candidate registry, question and falsification text, compatible numeric comparison, diagnostic-directed adaptive EOS. No ML or causal discovery claim. |
| 8–9 Evidence, provenance and export | Source origin/claim guards, wet-lab pending gate, strict archive verification and PROV parser, source/artifact hashes, actual typed replay. No external authenticity. |
| 10 UI | Overview, wizard, capabilities, research, job timeline/log, plots, coordinate viewer, evidence center and download. Functional API journey and browser screenshots. |
| 11 Conditional P2 | Selected held-out adaptive EOS, CIF/SDF/CSV export and comparison. Other optional scientific engines remain blocked. |
| 12–13 Standards and acceptance | Lock/CI/local ruff, unit/integration/security/real MD tests, measured baseline/current wall time; clean CI/second host not yet observed. |
| 14–16 Execution order and artifacts | Phases recorded in `IMPLEMENTATION_LOG.md`; required docs here; final report must distinguish executed, partial and blocked. |
