# Beyond ACDL: a cross-domain outcome-assurance system

**Status:** exploration and product design, not implemented functionality
**Working product name:** Proofline (placeholder; not a brand recommendation)

## Thesis

The reusable idea behind ACDL is not specific to scientific research. It is a disciplined way to take a goal, turn it into a bounded procedure, do the work, and return a verifiable account of what happened. That pattern applies wherever people currently move between requests, tools, operators, evidence, approvals and a final claim of completion.

The general product would be an **outcome-assurance workbench**: a durable case and workflow system that binds each consequential result to its inputs, actions, checks, exceptions, approvals and artifacts. It would help a team answer:

1. What outcome was requested, and under what constraints?
2. What evidence is relevant, current and trustworthy?
3. Which approved procedure was run, by whom or by what service?
4. What changed in the real system?
5. Which acceptance conditions passed, failed or remain unverified?
6. Who authorized consequential actions?
7. Can another person inspect or replay the record?

This does not mean one universal workflow should govern every industry. It means one reliable execution and evidence layer can host **domain-specific packs**. Each pack supplies the actual vocabulary, policies, integrations and acceptance logic. A safety validator for a database migration, for example, should not be reused as a validator for a medical authorization or a manufacturing lot.

## What transfers from ACDL

ACDL already demonstrates a narrow but useful substrate: typed requests, an allowlisted set of methods, durable SQLite job state, worker supervision, bounded resource observations, recorded attempts and events, evidence-origin labels, provenance records, verified bundles and explicit inconclusive or blocked states. Its UI and CLI submit to the same local execution service. Those are reusable platform ideas.

The demonstrated work is still a local scientific application. It has one active job per ledger, modest local models, a small source set, no remote scheduler, no hard operating-system sandbox and no verified production deployment. Its deterministic coarse-to-fine materials search is not a general agent or active-learning engine. The platform ideas transfer; scientific methods and claims do not.

This distinction matters because mature scientific workflow infrastructure already exists. AiiDA, for instance, provides automatic provenance, workflow execution, remote HPC support and high-throughput task management. Proofline would not be novel merely for putting a database, workflow runner and provenance viewer together. Its possible differentiation is a user-centered **case-to-outcome contract** spanning operational actions, risk gates and proof of acceptance across many tools. That claim would need comparison and independent use before it could be asserted as a genuine market or research distinction. See the [AiiDA 1.0 paper](https://www.nature.com/articles/s41597-020-00638-4).

## A domain-neutral record model

The durable unit should be a **case**: a bounded request or obligation with an owner, target outcome, deadline or service level, applicable policy, and an explicit state. A case connects to:

- **Subjects:** the service, customer, asset, batch, account, incident or document affected.
- **Claims:** statements such as “the change passed required checks” or “the lot meets this specification.”
- **Evidence:** source files, measurements, API responses, approvals, logs, screenshots, signatures or test results, each with provenance, freshness and integrity metadata.
- **Procedure:** a versioned, typed workflow with allowed operations, prerequisites and failure behavior.
- **Actions:** read-only observations, reversible changes, consequential changes or irreversible changes.
- **Checks:** executable acceptance conditions or human review steps, with scope and result.
- **Risks and controls:** hazards, policy rules, separation-of-duty requirements and compensating controls.
- **Events:** append-only records of decisions, attempts, handoffs, retries, state changes and human interventions.
- **Outputs:** the artifacts, changed systems and outcome claims the case produced.
- **Exception:** a first-class result when evidence conflicts, a dependency is absent, a check is inconclusive, or the workflow must stop.

The core workflow can be summarized as:

~~~mermaid
flowchart LR
    A[Request and objective] --> B[Typed case and acceptance contract]
    B --> C[Evidence intake and freshness checks]
    C --> D[Policy and risk evaluation]
    D -->|eligible| E[Versioned bounded procedure]
    D -->|missing or unsafe| X[Blocked or human review]
    E --> F[Approved connectors and workers]
    F --> G[Independent acceptance checks]
    G -->|pass| H[Outcome and evidence dossier]
    G -->|fail or unclear| X
    H --> I[Human decision for consequential action]
    I --> J[Post-action verification]
    J --> K[Close, monitor, or rollback]
    X --> L[Remediation, clarification, or safe stop]
    L --> C
~~~

The system should avoid a single vague “complete” flag. A case can be executed, but not accepted; accepted by automation, but not independently reviewed; or operationally complete, but waiting for a human authorization. State names and checks should make those differences visible.

## Opportunity map

These are opportunity areas, not claims that every proposed workflow has been built or that automation is appropriate in every setting.

| Area | Example case-to-outcome pipeline | Why the evidence layer helps | Main boundary |
|---|---|---|---|
| Software development and release | Request → change → tests → review → package → staged rollout → production health check | Connects requirements, code revision, test results, artifacts, approvals and deployment telemetry | A human owns merge and production authorization unless policy explicitly delegates them |
| Cybersecurity operations | Alert → evidence preservation → scoped investigation → containment proposal → approved response → recovery verification | Preserves incident timeline, sources, hypotheses, containment actions and proof of recovery | No autonomous destructive action, account lockout or evidence deletion |
| Manufacturing quality | Work order → material and machine records → inspection → nonconformance/CAPA → lot disposition | Ties a physical batch to instrument readings, calibration, operator checks and release decision | Equipment integration and validated measurement procedures are prerequisites |
| Finance close and reconciliation | Period close → source snapshots → matching rules → exceptions → approvals → signed close package | Makes every reported total traceable to source transactions and resolution decisions | No autonomous transfer, journal posting or alteration of source books |
| Compliance and audit | Obligation/control → evidence request → source collection → gap finding → remediation → audit package | Turns a recurring spreadsheet chase into versioned, time-bounded control evidence | A checklist cannot substitute for legal interpretation or independent audit |
| Healthcare administration | Referral or authorization case → eligibility evidence → required documentation → staff decision → status follow-up | Reduces missing-document loops and records what was submitted and when | Keep clinical judgment and regulated determinations with authorized professionals; strict privacy controls |
| Field service and maintenance | Failure report → diagnostic evidence → work order → parts and repair → functional test → return to service | Links the complaint to the repaired asset, technician actions, parts and post-repair test | Safety-critical equipment needs certified procedures and accountable sign-off |
| Supply chain and procurement | Need → approved supplier → quote and terms → shipment milestones → receipt inspection → payment eligibility | Connects commitments, provenance, delivery evidence, exceptions and acceptance | Purchase orders, supplier selection and money movement need policy and approval gates |
| Data and analytics operations | Business question → source contracts → freshness/quality checks → transformation → dashboard → lineage and alert | Makes dashboards operationally explainable and catches upstream drift before decisions rely on stale data | Metric definitions and data rights remain domain-owned |
| Media and product production | Brief → rights-cleared assets → production stages → QC → versioned delivery → acceptance | Tracks source assets, licenses, revisions, render/build settings and review comments | Rights, likeness, safety and editorial approval cannot be inferred from a file hash |
| Legal and contract operations | Intake → clause and obligation extraction → issue list → counsel review → negotiated version → executed copy and obligations calendar | Preserves document versions, cited clauses, reviewer decisions and follow-up duties | No autonomous legal advice, signature or jurisdictional conclusion |
| Public-sector service delivery | Application → eligibility evidence → caseworker checks → decision → notice → appeal or follow-up | Supports consistency and explainable case files across handoffs | Due process, accessibility, privacy and appeal rights must be designed into each service |

The most attractive first targets are not necessarily the most dramatic. Software release assurance is relatively feasible because source control, test runners, package metadata and deployment telemetry already have machine interfaces. Reconciliation, compliance evidence and maintenance records also have high recurring labor costs, but access control and system integration are harder. Cybersecurity and healthcare can have large potential value and unusually high consequences; they are poor places to begin with unrestricted automation.

## Reference workflow: from software change to verified release

This is the first vertical I would prototype because it is close to the current engineering environment and has measurable checks. Its purpose is not “an AI that writes and deploys code.” Its purpose is a release case that can prove which change was reviewed, which checks ran, what artifact was produced, what authorization was given, and whether the staged outcome stayed healthy.

| Stage | Inputs and operation | Evidence recorded | Safe result or stop condition |
|---|---|---|---|
| 1. Request | Link an issue or change request; state user impact, constraints and acceptance conditions | Request identity and version, owner, scope, policy | Stop if acceptance is not testable or change scope is unclear |
| 2. Plan | Create an isolated working copy; list touched components, risk class, checks and rollback path | Base revision, plan version, file scope, risk assessment | Require review for security, data migration or broad production effects |
| 3. Implement | Use a registered development workflow or human-authored change | Diff, authorship metadata supplied by the host, dependencies, generated artifacts | Do not let a plan rewrite its own policy or approval requirements |
| 4. Verify | Run declared unit, integration, type, lint, build and regression checks | Commands, tool versions, exit codes, logs, test counts, exceptions | Distinguish “not run” from “pass”; stop on required failures |
| 5. Inspect | Run static security, dependency, license and secret checks; review migration impact | Findings, package manifest/SBOM, scanner version, suppression rationale | Security findings do not become harmless through a green aggregate badge |
| 6. Package | Build a uniquely named artifact and compute its digest | Source revision, build recipe, package hashes, reproducibility metadata | Do not overwrite an artifact already tied to a release case |
| 7. Preview | Deploy to an isolated preview environment and exercise actual UI/API paths | Deployment identity, test account or fixture, screenshots, network and console outcomes | A ready deployment or HTTP 200 alone is not product acceptance |
| 8. Approve | Collect required independent review and release authorization | Reviewer identity, exact revision, decision, time, scope | Approval binds to a specific revision and expires when that revision changes |
| 9. Release | Human-authorized staged deployment, canary or rollout | Operator, target, deployment id, configuration and timing | Automated rollback may be permitted by explicit policy; forward release remains gated |
| 10. Confirm | Query health signals and user-visible acceptance conditions | Post-release checks, window, thresholds, alerts and any rollback | Close only when the declared verification window passes |
| 11. Close | Publish an evidence dossier and learning notes | Full case timeline, artifact links, approvals, exceptions and final state | Reopen on regression, incident or stale acceptance evidence |

A hypothetical machine-readable case could be:

~~~yaml
case:
  kind: software_release
  request: ISSUE-482
  subject: payments-api
  base_revision: 3f2c...
  target:
    revision: pending
    environment: production
  acceptance:
    required_checks:
      - unit_tests
      - integration_tests
      - dependency_audit
      - staged_api_smoke
      - error_rate_within_policy
    require_independent_review: true
    require_human_release_authorization: true
  actions:
    allowed_before_approval:
      - read_repository
      - run_registered_checks
      - build_artifact
      - create_isolated_preview
    gated:
      - merge
      - production_deploy
  rollback:
    plan: restore_previous_artifact
    authorization: policy_defined
~~~

This is an illustrative contract, not a working ACDL schema or an implemented Proofline command. A working version would need provider-specific integrations, identity and permission mapping, a tamper-evident evidence store, a safe runner, review and deployment gates, and threat modeling before handling real production credentials.

The corresponding command-line experience could make the same case legible to people who prefer scripts and CI:

~~~powershell
# Conceptual commands only; this CLI does not exist in the ACDL repository.
proofline case create --contract .\release-assurance.yaml
proofline plan validate CASE-1042
proofline run CASE-1042 --through preview
proofline evidence inspect CASE-1042
proofline review request CASE-1042 --revision 7ac91d
proofline release authorize CASE-1042 --environment production
proofline release execute CASE-1042 --strategy canary
proofline verify CASE-1042 --window 30m
proofline case close CASE-1042 --require acceptance
~~~

In CI, the safe stages could run automatically and publish their evidence. The release authorization would remain a separate, revision-bound decision; later steps would refuse to run if required checks were absent, if the approved revision changed, or if post-deployment signals breached policy.

## What makes a good domain pack

Each vertical pack should define a small set of explicit contracts rather than prompting a general-purpose agent to improvise:

1. **Entities and identity rules:** how the system distinguishes a repository, asset, lot, patient case, transaction or document version.
2. **Evidence rules:** accepted sources, freshness limits, custody requirements, legal basis, content sensitivity and provenance.
3. **Procedures:** typed steps with declared inputs, outputs, resource ceilings, idempotency, retries and stop behavior.
4. **Acceptance logic:** objective machine checks, human checks, independent checks and the difference between a missing result and a failed result.
5. **Risk tiers:** read-only, reversible, consequential and irreversible actions, with approval and separation-of-duty rules.
6. **Outcome vocabulary:** complete, accepted, rejected, inconclusive, blocked, needs-review, rolled-back and reopened.
7. **Evaluation set:** representative successful, failed, stale, conflicting, adversarial and exceptional cases.

A workflow should be designed so a normal completion, partial completion and safe failure are all useful outputs. It should never turn missing evidence into a favorable default.

## Platform shape

The reusable platform can remain compact:

- **Intake API and user interface:** create cases, inspect sources, specify constraints and see pending decisions.
- **Policy and contract evaluator:** verify request completeness, permissions, risk class and approval prerequisites before work begins.
- **Workflow registry:** signed or access-controlled, versioned procedure definitions with typed parameters and registered operation implementations.
- **Execution plane:** isolated workers with resource limits, leases, cancellation, idempotency and explicit retries.
- **Evidence ledger:** immutable event history, linked source and result artifacts, transformation lineage, identity and timestamps.
- **Verifier plane:** checks that are separate from the action that produced an output where feasible; domain-specific acceptance rules.
- **Approval service:** binds a human decision to a precise case revision, action, environment and artifact.
- **Delivery adapter:** opens a pull request, creates a QA package, marks a lot disposition as pending, or prepares a decision packet without quietly exceeding its authorization.
- **Observability and recovery:** queue depth, stale leases, blocked cases, failed checks, drift signals and safe replay.

An LLM can help clarify a request, draft a plan, identify missing evidence or summarize a completed dossier. It should not be the authority that certifies its own success. The executor should accept only typed, validated requests and registered actions. Policy should constrain actions independently of model output.

## Safety, privacy and trust

Cross-industry reach increases risk. The platform should require:

- least-privilege connectors with scoped credentials and auditable access;
- no secrets embedded in evidence bundles or model prompts;
- tenant isolation, retention and deletion rules for personal, commercial and regulated data;
- a clear boundary between read operations and real-world state changes;
- mandatory human authorization for irreversible, safety-critical or legally significant decisions;
- approval invalidation when code, inputs, target environment or procedure version changes;
- independent checks for high-consequence outcomes;
- rollback and incident paths tested before rollout;
- signed evidence using keys held outside the artifact being signed;
- explicit policies for stale data, conflicting evidence, model uncertainty and missing sources.

“Human in the loop” is not sufficient by itself. The human needs the exact evidence and action scope, enough context to make a decision, a clear way to reject or defer, and protection from approvals being silently carried across revisions.

## Build sequence

### Phase 1: prove one safe domain

Build software release assurance in a non-production repository. Integrate source control, tests, package generation, dependency/security reports, preview deployment metadata and post-deployment checks. Require human merge and production gates. Compare the workflow against the team’s current release checklist.

### Phase 2: prove the core abstractions

Generalize the case/evidence/approval interfaces only after the first vertical reveals stable needs. Add a second domain with different evidence types—manufacturing quality or finance reconciliation would test the model better than another software workflow.

### Phase 3: harden multi-user operation

Add identity, roles, tenant boundaries, secrets management, signed evidence, durable queue management, backup/restore, incident response and resource isolation. Run adversarial tests, not just happy-path acceptance tests.

### Phase 4: measure operational benefit

Measure time to verified outcome, manual touches, missed checks, rework, queue delay, false acceptance, false block, rollback rate and reproducibility. Compare to a baseline workflow, include failures and exceptions, and have people outside the implementation team attempt the tasks.

### Phase 5: expand through domain packs

Admit a new industry only when a pack has a real operator, a real source of evidence, defined acceptance criteria, permitted integrations and a tested review path. A long connector list is not proof of useful capability.

## How to know whether it matters

The system’s impact should be measured in outcomes, not in the number of integrations or automated steps. Useful evidence would include:

- more cases reaching a correct, independently accepted outcome per unit of staff time;
- fewer incomplete or stale evidence submissions;
- lower rework without an increase in false approvals;
- faster recovery from worker, connector or source failures;
- successful replay by an independent operator from the stored case record;
- fewer changes reaching production or physical release without required checks;
- user trust and adoption across more than the builder’s own workstation.

For high-stakes domains, a wrong green result is much more damaging than a cautious block. False-accept rate, missed hazards and recovery performance should therefore be reported alongside speed or labor savings.

## Honest novelty and impact boundary

There is no evidence from this design exercise that Proofline would be a novel scientific contribution, a unique product category or a market-leading system. Workflow engines, audit systems, CI/CD, manufacturing execution, case management, GRC and self-driving laboratories already solve important parts of this problem. Self-driving laboratories themselves are an established field, with a long history of combining automation and decision-making; see the [review of self-driving laboratories for chemistry and materials science](https://pubs.acs.org/doi/10.1021/acs.chemrev.4c00055).

The product hypothesis worth testing is narrower: teams may benefit from an **evidence-first, policy-bounded workflow layer** that crosses their existing tools and makes the final acceptance claim inspectable. Whether that is rare, better, or commercially valuable is an empirical question. It needs a real user, a measurable painful workflow, comparison against existing platforms and a validated reduction in missed work or evidence-chasing.

For ACDL specifically, the honest next step is a local software-release assurance pilot with no production credentials. That would test the transferable execution and evidence ideas without pretending the scientific calculation engines are general-purpose business automation.
