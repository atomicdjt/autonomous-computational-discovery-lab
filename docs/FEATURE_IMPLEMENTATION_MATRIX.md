# Verified feature status — 2026-10-14

`VERIFIED` means observed locally with the indicated bounded scope. `PARTIAL` identifies working but incomplete research or product behavior. `BLOCKED` means a dependency, data, scientific protocol or authorization is absent. Tests and output paths are in [acceptance](ACCEPTANCE.md).

| Capability | Status | Evidence and precise limit |
|---|---|---|
| Seven FCC EMT EOS methods | VERIFIED | Al, Cu, Ag, Au, Ni, Pd, Pt each ran and exported a checked bundle. Birch–Murnaghan residuals and alternative EOS spread are numerical sensitivity only. |
| Adaptive materials workflow | VERIFIED | Copper ran up to three bounded grids and evaluated predeclared held-out offsets. It is a deterministic heuristic, not Bayesian optimization or physical accuracy validation. |
| RDKit conformers and descriptors | VERIFIED | Aspirin, alternate seed, charged ammonium and unspecified-stereochemistry input executed. MMFF energies are absolute force-field potential energies within a generated ensemble; no strain/affinity inference. |
| Unsupported molecular graph handling | VERIFIED | Invalid ring blocks; cisplatin-like missing MMFF does not switch to UFF; isolated sodium ion yields an inconclusive applicability result without an MMFF energy, LogP or QED property. |
| OpenMM minimization | VERIFIED | Actual alanine dipeptide Amber14 forces/energies; 1,000-step Reference run met RMS-force tolerance. A 50-step run was inconclusive despite lower energy. |
| Short OpenMM dynamics | VERIFIED | Vacuum and TIP3P-FB water runs emitted topology, DCD, state XML, checkpoint and actual potential/kinetic/temperature records. No equilibrium, converged free energy or binding claim. |
| Durable jobs | VERIFIED | SQLite WAL, idempotent submissions, immutable outcomes, double-claim prevention, actual parent-crash recovery and explicit resume tested. Only one active job per ledger; no automatic drain of a multi-job queue. |
| Resource safety | PARTIAL | Zero-spend method allowlist, wall/RSS/disk sampling and thread limits work. No hard OS cgroup/job-object sandbox, no multi-host scheduler. |
| Public source adapters | PARTIAL | Ten fixed exact-ID endpoint contracts and offline fixtures. PubChem CID 2244 and ChEMBL CHEMBL25 were fetched live; the other eight endpoints were not all live-probed. PubChem/ChEMBL structure-to-RDKit integration is real; other providers are retrieval only. |
| Research registry and comparison | PARTIAL | Persistent projects, hypotheses/falsification text and candidates; same-identity/condition/method comparison rejects incompatible properties. No automated literature synthesis, target ranking, active learning or causal discovery. |
| Provenance and archive | VERIFIED | Generated ZIPs pass strict manifest/size/hash/path/member checks and PROV parser/reference checks; typed request replay returned matching copper a0 on this host. Neither external authorship nor cross-platform bit identity is established. |
| Scientist UI | VERIFIED | Loopback server, overview/wizard/jobs/logs/plots/coordinate projection/capabilities/evidence/project entry, CSRF token, mobile layout. Full API journey created a project, ran Cu, retrieved plots/archive and checked hash. Visual screenshot inspection was performed. |
| MDForge Bromantane–CB[7] case | PARTIAL | Correct primary-source import and claim guard. ACDL has **no independently computed host–guest Ka/ΔG**, so no benchmark error or chemical accuracy score. |
| Wet-lab confirmation | BLOCKED | Submissions stay pending independent custody/protocol review; no authorized facility, raw assay data or human review mechanism. |
| Optional engines/HPC | BLOCKED | Quantum ESPRESSO, ORCA, GROMACS, LAMMPS, xTB, SLURM and remote/cloud integrations have no verified end-to-end local execution. Discovery does not equal operation. |
| Dependency/CI coverage | PARTIAL | Python 3.13 lock, packaged UI files, local ruff correctness rules and GitHub light matrix added. GitHub CI and clean second-host install have not been executed here. |
