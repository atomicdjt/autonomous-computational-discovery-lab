# Scientific integrity audit — 2026-10-14

## MDForge source reconciliation

Primary paper versions v1 and v2 were fetched, including v2 section 5.5 and Figure 4.
The current paper is [arXiv:2606.12916v2](https://arxiv.org/html/2606.12916v2).
The source states Krel=4.26 over three guest-ratio mixtures against FMTA with
Ka approximately 2e12 M^-1, and reports Bromantane-CB[7] Ka approximately
8e12 M^-1 and Delta Gexp approximately -17.6 kcal/mol.

The former ACDL Ka=4.2e9, Delta Gexp=-13.1 +/-0.4, computed -13.8 +/-0.8,
0.70 kcal/mol error and BENCHMARK_QUALIFIED are unsupported and superseded.
The accessed source text does not establish the handoff's buffer/pH/temperature
or these uncertainties. New records leave those quantities unknown.

The [source repository](https://github.com/Zehong-Wang/MDForge) was inspected at
commit `434fa1d492212c212ef85a1996f86f3e8109132f`. Its data directory contains
acquisition instructions, not raw prospective Bromantane NMR or free-energy
outputs. We did not run its external dataset-fetch script or execute its pipelines.
Its README describes separate AmberTools/OpenMM simulation environment and
about two A40 GPU-hours per guest. ACDL's RX 570 and guest-only MMFF94 work do
not reproduce this protocol. No comparable calculated value or error is emitted.

The module retains a source-audited literature case and separately executes a
guest conformer sanity check. Both origin and claim scope are explicit. Wet-lab
corroboration of ACDL remains PENDING; manual submissions await custody and
independent protocol review.

## Corrections

- Thermodynamic functions use dimensionless Kd/C0, finite positive inputs and
  explicit temperature. Overflow/underflow fail rather than emitting zero/infinity.
- Cheng-Prusoff returns Ki only after qualifying competitive-equilibrium assumptions.
- MMFF94 potential energy is named correctly. It cannot establish strain without
  a pose/reference difference or determine affinity. Missing coverage invokes no UFF fallback.
- EOS model-form spreads and residuals are numerical diagnostics, not physical
  error bars. Positive bulk curvature is not a complete elastic stability test.
- Unknown conditions default to null, not fictional physiological conditions.
- Imported values cannot be silently promoted to independent computations or
  qualified benchmarks. Numerical checks are scoped to their executed protocol.

Archived baseline bundles retain the original bytes and are historical evidence
of the defect. Integrity-valid does not mean scientifically valid.

## Acceptance findings after implementation

The first 17-case broad run exposed an isolated sodium ion for which RDKit could
construct a trivial zero-energy MMFF object. That was not a molecular conformer
or meaningful force-field potential. The result was superseded, without deleting
its evidence. The corrected second run (`demonstrations/acceptance_20261014_171527`)
marks `[Na+]` **inconclusive** and publishes no MMFF energy, LogP or QED property.
The test suite now checks this domain gate.

The two finite aspirin ensembles yielded lowest generated MMFF94 potentials
of 18.910 and 20.833 kcal/mol for seeds 42 and 43. The difference shows
sampling dependence of these particular pruned ensembles; it is not a
statistical confidence interval or solution conformational free energy.

The 0.1 ps vacuum and 0.02 ps explicit-water OpenMM acceptance trajectories
have measured mean kinetic temperatures about 184 K and 160 K against a
298.15 K thermostat setting. Numerical finite-state/gross-heating checks passed,
but neither run establishes equilibration or a thermodynamic observable. The
one-frame water run has no meaningful temperature distribution. More replicas,
longer sampling, autocorrelation and predeclared equilibrium criteria are needed.

All seven FCC EMT values are static empirical-model outputs with 0 K input
conditions. Fit RMSE and Birch/Murnaghan/Vinet spreads are diagnostic sensitivity,
not experimental standard errors. Actual external reference comparison remains
open; [acceptance](../ACCEPTANCE.md) reports the observed values and limits.
