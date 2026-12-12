"""Scientist-facing Command Line Interface (acdl) for ACDL.

Provides commands to inspect system status, run smoke checks, execute molecular
and materials discovery campaigns, audit benchmarks, and track wet-lab milestones.
"""

from pathlib import Path
from typing import Optional
import json
from uuid import uuid4
import typer
from rich.table import Table

from acdl.benchmarks.mdforge_cb7 import MDForgeBromantaneCB7Benchmark
from acdl.benchmarks.wetlab_tracker import WetLabMilestoneTracker
from acdl.connectors.registry import GLOBAL_CONNECTOR_REGISTRY
from acdl.core.bundle import ReproducibilityBundle
from acdl.core.provenance import get_environment_fingerprint
from acdl.core.state_machine import WorkflowState
from acdl.engines.molecular_openmm import ALANINE_DIPEPTIDE_PDB, OpenMMInput, OpenMMMolecularEngine
from acdl.engines.registry import GLOBAL_ENGINE_REGISTRY
from acdl.reporting.generator import EvidenceReportGenerator
from acdl.reporting.views import (
    console,
    render_connector_table,
    render_engine_table,
    render_property_table,
    render_wetlab_panel,
)
from acdl.workflows.materials_campaign import MaterialsCampaignConfig, MaterialsCampaignRunner
from acdl.workflows.molecular_campaign import MolecularCampaignConfig, MolecularCampaignRunner
from acdl.domain import JobRequest, MethodKind, ResearchProject, Candidate
from acdl.service import ExecutionService
from acdl.core.serialization import read_json


app = typer.Typer(
    name="acdl",
    help="Autonomous Computational Discovery Lab - Scientific Computing Platform",
    add_completion=False,
)
materials_app = typer.Typer(help="Materials discovery workspace commands")
molecular_app = typer.Typer(help="Molecular discovery workspace commands")
benchmark_app = typer.Typer(help="Discovery benchmarks and validation suites")
wetlab_app = typer.Typer(help="Experimental wet-lab milestone tracker")
bundle_app = typer.Typer(help="Reproducibility bundle verification and audit")
report_app = typer.Typer(help="Audit and evidence report generators")
jobs_app = typer.Typer(help="Durable local jobs, plans, recovery and typed replay")
sources_app = typer.Typer(help="Public exact-ID retrieval with source snapshots")
projects_app = typer.Typer(help="Research questions, hypotheses and candidate ledger")

app.add_typer(materials_app, name="materials")
app.add_typer(molecular_app, name="molecular")
app.add_typer(benchmark_app, name="benchmark")
app.add_typer(wetlab_app, name="wetlab")
app.add_typer(bundle_app, name="bundle")
app.add_typer(report_app, name="report")
app.add_typer(jobs_app, name="jobs")
app.add_typer(sources_app, name="sources")
app.add_typer(projects_app, name="projects")


@app.command("status")
def status_cmd():
    """Display comprehensive environment, engine, and connector status."""
    console.print("[bold blue]=== ACDL Scientific Platform Status ===[/bold blue]\n")

    # Environment
    env = get_environment_fingerprint()
    console.print(f"[bold cyan]Host OS:[/bold cyan] {env['os']}")
    console.print(f"[bold cyan]Python:[/bold cyan] {env['python_version'].split()[0]} ({env['python_executable']})")
    console.print(f"[bold cyan]CPU Cores:[/bold cyan] {env['cpu_count']}\n")

    # Engines Table
    engines = GLOBAL_ENGINE_REGISTRY.list_all_metadata()
    console.print(render_engine_table(engines))
    console.print("")

    # Connectors Table
    connectors = GLOBAL_CONNECTOR_REGISTRY.list_all_metadata()
    console.print(render_connector_table(connectors))
    console.print("")

    # Wet-Lab Milestone Panel
    tracker = WetLabMilestoneTracker()
    console.print(render_wetlab_panel(tracker.get_status()))


@app.command("smoke")
def smoke_cmd():
    """Run minimal known-answer smoke tests on all registered computational engines."""
    console.print("[bold blue]Running Smoke Checks on Computational Engines...[/bold blue]\n")
    results = GLOBAL_ENGINE_REGISTRY.run_smoke_checks()

    table = Table(title="Engine Smoke Check Results", border_style="cyan")
    table.add_column("Engine", style="cyan")
    table.add_column("Passed", style="bold")
    table.add_column("Observed Value", style="white")
    table.add_column("Message", style="yellow")

    for name, res in results.items():
        status_text = "[green]PASS[/green]" if res.passed else "[red]FAIL / UNAVAILABLE[/red]"
        table.add_row(name, status_text, res.observed_value or "N/A", res.message)

    console.print(table)


@materials_app.command("run")
def materials_run_cmd(
    element: str = typer.Option("Cu", "--element", "-e", help="Element symbol (e.g. Cu, Al)"),
    crystal_structure: str = typer.Option("fcc", "--crystal-structure", "-s", help="Lattice type (fcc)"),
    lattice_guess: float = typer.Option(3.6, "--lattice-guess", "-a", help="Initial guess in Angstroms"),
    strain_range: float = typer.Option(0.05, "--strain-range", help="Strain range fraction (+/-)"),
    points: int = typer.Option(7, "--points", "-p", help="Number of volume sample points"),
    campaign_id: Optional[str] = typer.Option(None, "--campaign-id", "-c", help="Campaign label; results receive immutable job IDs"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace", help="Workspace containing the local ledger"),
    question: str = typer.Option("", "--question", help="Research question"),
):
    """Execute real Materials Discovery Campaign (ASE EMT EOS & Bulk Modulus)."""
    campaign_id = campaign_id or f"mat_{uuid4().hex[:12]}"
    console.print(f"[bold green]Starting Materials Discovery Campaign: {campaign_id}[/bold green]")
    config = MaterialsCampaignConfig(
        campaign_id=campaign_id,
        element=element,
        crystal_structure=crystal_structure,
        lattice_guess=lattice_guess,
        strain_range=strain_range,
        points=points,
        workspace_dir=workspace,
        question=question,
    )
    runner = MaterialsCampaignRunner(config)
    res = runner.run()

    if res.state == WorkflowState.BLOCKED:
        console.print(f"\n[bold yellow]Campaign BLOCKED:[/bold yellow] {res.blocker_message}\n")
        raise typer.Exit(code=2)
    elif res.state == WorkflowState.FAILED:
        console.print(f"\n[bold red]Campaign FAILED:[/bold red] {res.error_message}\n")
        raise typer.Exit(code=1)

    console.print(f"\n[bold green]Campaign Completed with State: {res.state.value.upper()}[/bold green]\n")
    console.print(render_property_table(res.properties))

    if res.eos_result:
        console.print(f"\n[cyan]Equilibrium Lattice Constant (a0):[/cyan] {res.eos_result.equilibrium_lattice_constant_ang:.4f} A")
        console.print(f"[cyan]Equilibrium Volume (V0):[/cyan] {res.eos_result.equilibrium_volume_ang3:.4f} A^3")
        console.print(f"[cyan]Bulk Modulus (B0):[/cyan] {res.eos_result.bulk_modulus_gpa:.2f} GPa")
        console.print(f"[cyan]EOS Fit Quality (R^2):[/cyan] {res.eos_result.fit_r_squared:.6f}")

    console.print(f"\n[bold cyan]Reproducibility Bundle Created:[/bold cyan] {res.bundle_path}")
    console.print(f"Persisted job: {res.job_id}")
    if res.state == WorkflowState.INCONCLUSIVE:
        raise typer.Exit(3)


@molecular_app.command("run")
def molecular_run_cmd(
    smiles: str = typer.Option("CC(=O)Oc1ccccc1C(=O)O", "--smiles", "-s", help="SMILES string"),
    name: str = typer.Option("Aspirin", "--name", "-n", help="Molecule name"),
    conformers: int = typer.Option(5, "--conformers", "-k", help="Number of 3D conformers"),
    seed: int = typer.Option(42, "--seed", help="Deterministic RNG seed"),
    campaign_id: Optional[str] = typer.Option(None, "--campaign-id", "-c", help="Campaign label; results receive immutable job IDs"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace", help="Workspace containing the local ledger"),
    question: str = typer.Option("", "--question", help="Research question"),
):
    """Execute real Molecular Discovery Campaign (RDKit ETKDGv3 + MMFF94)."""
    campaign_id = campaign_id or f"mol_{uuid4().hex[:12]}"
    console.print(f"[bold green]Starting Molecular Discovery Campaign: {campaign_id}[/bold green]")
    config = MolecularCampaignConfig(
        campaign_id=campaign_id,
        smiles=smiles,
        name=name,
        num_conformers=conformers,
        random_seed=seed,
        workspace_dir=workspace,
        question=question,
    )
    runner = MolecularCampaignRunner(config)
    res = runner.run()

    if res.state == WorkflowState.BLOCKED:
        console.print(f"\n[bold yellow]Campaign BLOCKED:[/bold yellow] {res.blocker_message}\n")
        raise typer.Exit(code=2)
    elif res.state == WorkflowState.FAILED:
        console.print(f"\n[bold red]Campaign FAILED:[/bold red] {res.error_message}\n")
        raise typer.Exit(code=1)

    console.print(f"\n[bold green]Campaign Completed with State: {res.state.value.upper()}[/bold green]\n")
    console.print(render_property_table(res.properties))

    if res.molecular_result:
        m = res.molecular_result
        console.print(f"\n[cyan]Formula:[/cyan] {m.formula} | [cyan]MW:[/cyan] {m.molecular_weight:.2f} g/mol")
        logp = f"{m.logp:.2f}" if m.logp is not None else "not applicable"
        qed = f"{m.qed_score:.3f}" if m.qed_score is not None else "not applicable"
        console.print(f"[cyan]LogP:[/cyan] {logp} | [cyan]TPSA:[/cyan] {m.tpsa:.2f} A^2 | [cyan]QED:[/cyan] {qed}")
        energy = f"{m.lowest_energy_kcal:.2f} kcal/mol" if m.lowest_energy_kcal is not None else "Unavailable (MMFF94 parameters missing)"
        console.print(f"[cyan]Lowest Optimized MMFF94 Potential Energy:[/cyan] {energy}")
        console.print(f"[cyan]Conformers:[/cyan] requested {m.requested_conformers}, generated {m.generated_conformers}")
        console.print(f"[cyan]Steric Clashes (< 0.8 A):[/cyan] {m.steric_clash_count}")

    console.print(f"\n[bold cyan]Reproducibility Bundle Created:[/bold cyan] {res.bundle_path}")
    console.print(f"Persisted job: {res.job_id}")
    if res.state == WorkflowState.INCONCLUSIVE:
        raise typer.Exit(3)


@molecular_app.command("openmm")
def molecular_openmm_cmd(
    pdb_file: Optional[str] = typer.Option(None, "--pdb", "-p", help="Path to input PDB file (default: Alanine Dipeptide benchmark)"),
    system_name: str = typer.Option("AlanineDipeptide", "--system", "-s", help="Name of system"),
    steps: int = typer.Option(200, "--steps", "-m", help="Max minimization iterations"),
    platform: str = typer.Option("CPU", "--platform", help="OpenMM platform (CPU, Reference)"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace"),
):
    """Execute OpenMM molecular mechanics energy minimization on CPU/Reference platform."""
    console.print(f"[bold green]Starting OpenMM Minimization: {system_name}[/bold green]")
    pdb_text = Path(pdb_file).read_text(encoding="utf-8") if pdb_file else ALANINE_DIPEPTIDE_PDB
    job = execute_request(JobRequest(campaign_id=f"min_{uuid4().hex[:12]}", kind=MethodKind.OPENMM_MINIMIZE,
        parameters={"pdb_text": pdb_text, "system_name": system_name, "max_minimization_steps": steps, "platform_name": platform}), workspace)
    if not job.get("outcome"):
        exit_for_job(job)
    from acdl.engines.molecular_openmm import OpenMMResult
    res = OpenMMResult.model_validate(job["outcome"]["result"])

    console.print(f"\n[cyan]Platform Used:[/cyan] {res.platform_used}")
    console.print(f"[cyan]Particles:[/cyan] {res.num_particles}")
    console.print(f"[cyan]Initial Potential Energy:[/cyan] {res.initial_energy_kj_mol:.2f} kJ/mol")
    console.print(f"[cyan]Minimized Potential Energy:[/cyan] {res.minimized_energy_kj_mol:.2f} kJ/mol")
    console.print(f"[cyan]Delta E:[/cyan] {res.minimized_energy_kj_mol - res.initial_energy_kj_mol:.2f} kJ/mol")
    console.print(f"[cyan]Converged:[/cyan] {res.converged}\n")
    console.print(render_property_table(res.property_records))
    console.print(f"Job: {job['id']} | State: {job['state']} | Bundle: {job['outcome']['bundle_path']}")
    exit_for_job(job)


@benchmark_app.command("mdforge")
def benchmark_mdforge_cmd():
    """Audit the MDForge Bromantane-CB[7] primary-source literature case."""
    console.print("[bold blue]Auditing MDForge Bromantane-CB[7] Benchmark...[/bold blue]\n")
    bm = MDForgeBromantaneCB7Benchmark()
    res = bm.run_benchmark_audit()

    console.print(f"[bold green]System:[/bold green] {res.host_name} + {res.guest_name}")
    console.print(f"[bold cyan]Source-reported NMR Ka:[/bold cyan] ~{res.experimental_ka_molar_inv:.2e} M^-1")
    console.print(f"[bold cyan]Source-reported Delta G:[/bold cyan] ~{res.source_reported_delta_g_kcal_mol:.1f} kcal/mol (uncertainty not reported)")
    console.print("[bold yellow]ACDL binding free-energy calculation:[/bold yellow] NOT EXECUTED; no error/chemical-accuracy claim")
    console.print(f"[bold magenta]Task Classification:[/bold magenta] {res.task_classification.value} ({res.evidence_state.badge})\n")

    console.print("[bold red]Disclosed Caveats & Limitations:[/bold red]")
    for lim in res.limitations:
        console.print(f"  * {lim}")


@wetlab_app.command("status")
def wetlab_status_cmd():
    """Inspect prospective wet-lab milestone tracker."""
    tracker = WetLabMilestoneTracker()
    console.print(render_wetlab_panel(tracker.get_status()))


@wetlab_app.command("ingest")
def wetlab_ingest_cmd(
    entity: str = typer.Option(..., "--entity", "-e", help="Exact compound identity supplied by the submitter"),
    host: str = typer.Option(..., "--host", "-t", help="Exact host/receptor supplied by the submitter"),
    property_name: str = typer.Option(..., "--property", help="Measured property name"),
    value: float = typer.Option(..., "--value", "-v", help="Submitted measured value"),
    units: str = typer.Option(..., "--units", "-u", help="Submitted units"),
    replicates: int = typer.Option(..., "--replicates", "-r", help="Declared independent replicate count"),
    controls_passed: bool = typer.Option(..., "--controls/--no-controls", help="Submitter's claim that assay controls passed"),
    protocol: str = typer.Option(..., "--protocol", help="Submitted protocol identity; independently reviewed separately"),
    raw_hash: str = typer.Option(..., "--raw-hash", help="64-character SHA-256 of the submitted raw assay record"),
    prospective_hash: Optional[str] = typer.Option(None, "--prospective-hash", help="SHA-256 hash of locked pre-experimental prediction"),
    retrospective: bool = typer.Option(False, "--retrospective", help="Mark as retrospective published comparison"),
):
    """Review submitted assay metadata; this cannot confirm the wet-lab milestone."""
    console.print(f"[bold blue]Reviewing unverified assay metadata submitted for {entity}...[/bold blue]\n")
    tracker = WetLabMilestoneTracker()
    status, notes = tracker.ingest_experimental_data(
        entity_name=entity,
        host_or_target=host,
        property_name=property_name,
        measured_value=value,
        units=units,
        replicates_count=replicates,
        controls_passed=controls_passed,
        protocol_description=protocol,
        raw_data_sha256=raw_hash,
        prospective_prediction_hash=prospective_hash,
        is_retrospective_literature=retrospective,
    )

    for n in notes:
        console.print(f"  * {n}")
    console.print("")
    console.print(render_wetlab_panel(tracker.get_status()))


@bundle_app.command("verify")
def bundle_verify_cmd(
    bundle_path: str = typer.Argument(..., help="Path to reproducibility bundle .zip archive")
):
    """Verify bounded archive membership, SHA-256 hashes and PROV graph structure."""
    console.print(f"[bold blue]Verifying Reproducibility Bundle:[/bold blue] {bundle_path}\n")
    is_valid, details = ReproducibilityBundle.verify_bundle_archive(bundle_path)
    if is_valid:
        console.print(f"[bold green]BUNDLE VERIFICATION PASSED[/bold green]")
        console.print(f"Files verified: {details['files_checked']} (All SHA-256 hashes matched)")
        console.print("PROV graph: [green]parseable and structurally consistent[/green] (no external authenticity attestation)")
        console.print("Replay guide: [green]present[/green] (execution is a separate step)")
    else:
        console.print(f"[bold red]BUNDLE VERIFICATION FAILED[/bold red]")
        for msg in details.get("messages", []):
            console.print(f"  * [red]{msg}[/red]")
        raise typer.Exit(code=1)


@report_app.command("audit")
def report_audit_cmd(
    output_file: Optional[str] = typer.Option(None, "--output", "-o", help="Path to write Markdown audit report")
):
    """Generate and display complete platform integrity and environment audit report."""
    rep = EvidenceReportGenerator.generate_system_audit_report()
    if output_file:
        Path(output_file).write_text(rep, encoding="utf-8")
        console.print(f"[green]Audit report written to: {output_file}[/green]")
    else:
        console.print(rep)


def execute_request(request: JobRequest, workspace: Path, rerun: bool = False):
    service = ExecutionService(workspace)
    try:
        job = service.submit(request, rerun=rerun)
    except ValueError as exc:
        console.print(f"BLOCKED: {exc}")
        raise typer.Exit(2)
    return service.run(job["id"])


def exit_for_job(job: dict):
    if job["state"] in {"failed", "blocked", "inconclusive", "cancelled", "paused", "queued", "running", "checking"}:
        console.print(f"State: {job['state']} | Details: {(job.get('error') or {}).get('message', 'Inspect persisted job timeline')}")
        raise typer.Exit({"failed": 1, "blocked": 2, "inconclusive": 3, "cancelled": 4}.get(job["state"], 5))


@molecular_app.command("md")
def molecular_md_cmd(
    steps: int = typer.Option(1000, "--steps"), equilibration: int = typer.Option(200, "--equilibration"),
    platform: str = typer.Option("CPU", "--platform"), solvate: bool = typer.Option(False, "--solvate"),
    pdb_file: Optional[Path] = typer.Option(None, "--pdb"), workspace: Path = typer.Option(Path.cwd(), "--workspace"),
    seed: int = typer.Option(42, "--seed"), campaign_id: Optional[str] = typer.Option(None, "--campaign-id"),
):
    """Execute bounded Langevin MD, preserving real trajectory/state/checkpoint and diagnostics."""
    parameters = {"production_steps": steps, "equilibration_steps": equilibration, "platform_name": platform, "solvate": solvate, "seed": seed}
    if pdb_file:
        if pdb_file.stat().st_size > 1_000_000:
            console.print("BLOCKED: PDB exceeds 1 MB")
            raise typer.Exit(2)
        parameters["pdb_text"] = pdb_file.read_text(encoding="utf-8")
    job = execute_request(JobRequest(campaign_id=campaign_id or f"md_{uuid4().hex[:12]}", kind=MethodKind.OPENMM_MD, parameters=parameters), workspace)
    if job.get("outcome"):
        result = job["outcome"]["result"]
        console.print(f"Job {job['id']} | {job['state']} | {result['platform_used']} | {result['production_time_ps']} ps production")
        console.print(json.dumps(result["diagnostics"], indent=2))
        console.print(f"Bundle: {job['outcome']['bundle_path']}")
    exit_for_job(job)


@materials_app.command("adaptive")
def adaptive_cmd(element: str = typer.Option("Cu", "--element"), lattice_guess: float = typer.Option(3.6, "--lattice-guess"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    """Run up to three diagnostic-directed EMT grids and excluded held-out energy checks."""
    job = execute_request(JobRequest(campaign_id=f"adaptive_{uuid4().hex[:12]}", kind=MethodKind.ADAPTIVE_EOS,
        parameters={"element": element, "lattice_constant_guess": lattice_guess}), workspace)
    if job.get("outcome"):
        result = job["outcome"]["result"]
        console.print(f"Job: {job['id']} | Grids: {len(result['iterations'])} | Held-out energy RMSE: {result['heldout_rmse_ev']:.6g} eV")
        console.print(f"Bundle: {job['outcome']['bundle_path']}")
    exit_for_job(job)


@sources_app.command("fetch")
def source_fetch_cmd(provider: str = typer.Argument(...), identifier: str = typer.Argument(...),
    offline: bool = typer.Option(False, "--offline"), refresh: bool = typer.Option(False, "--refresh"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    """Fetch an exact public identifier, or read a checksum-verified cached snapshot."""
    from acdl.connectors.public_data import PublicDataConnector, SourceError
    try:
        snapshot = PublicDataConnector(provider, workspace / ".acdl" / "sources").fetch(identifier, offline=offline, refresh=refresh)
    except (ValueError, SourceError) as exc:
        console.print(f"SOURCE BLOCKED/FAILED: {exc}")
        raise typer.Exit(2)
    console.print(json.dumps(snapshot.model_dump(mode="json", exclude={"raw_response"}), indent=2))


@molecular_app.command("from-source")
def molecular_source_cmd(provider: str = typer.Option("pubchem", "--provider"), identifier: str = typer.Option("2244", "--id"),
    name: str = typer.Option("Source molecule", "--name"), offline: bool = typer.Option(False, "--offline"),
    conformers: int = typer.Option(5, "--conformers"), question: str = typer.Option("", "--question"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    """Resolve an authoritative chemical identity, check InChIKey, compute conformers and archive the source."""
    from acdl.connectors.public_data import source_molecular_request, SourceError
    try:
        request = source_molecular_request(workspace, provider, identifier, campaign_id=f"source_mol_{uuid4().hex[:12]}", name=name, offline=offline, question=question, conformers=conformers)
    except (ValueError, SourceError) as exc:
        console.print(f"SOURCE BLOCKED: {exc}")
        raise typer.Exit(2)
    job = execute_request(request, workspace)
    console.print(f"Job: {job['id']} | {job['state']}")
    if job.get("outcome"):
        console.print(f"Identity: {job['outcome']['result']['inchikey']} | Bundle: {job['outcome']['bundle_path']}")
    exit_for_job(job)


@jobs_app.command("list")
def jobs_list_cmd(workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    jobs = ExecutionService(workspace).ledger.list_jobs()
    table = Table(title="Durable local jobs")
    for column in ("ID", "Campaign", "Method", "State", "Revision"):
        table.add_column(column)
    for job in jobs:
        table.add_row(job["id"], job["campaign_id"], job["request"]["kind"], job["state"], str(job["revision"]))
    console.print(table)


@jobs_app.command("show")
def job_show_cmd(job_id: str = typer.Argument(...), workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    service = ExecutionService(workspace)
    job = service.ledger.get(job_id)
    console.print(json.dumps({k: v for k, v in job.items() if k not in {"outcome", "identity"}}, indent=2))
    console.print(json.dumps(service.ledger.events(job_id), indent=2))


@jobs_app.command("replay")
def job_replay_cmd(request_file: Path = typer.Option(..., "--request"), workspace: Path = typer.Option(Path.cwd(), "--workspace"),
    queue_only: bool = typer.Option(False, "--queue")):
    """Run a validated typed request. No scripts or shell commands from an archive are executed."""
    request = JobRequest.model_validate(read_json(request_file, 4 * 1024 * 1024))
    service = ExecutionService(workspace)
    job = service.submit(request, rerun=True)
    if not queue_only:
        job = service.run(job["id"])
    console.print(f"Job: {job['id']} | State: {job['state']}")
    if job.get("outcome"):
        console.print(f"Bundle: {job['outcome']['bundle_path']}")
    if not queue_only:
        exit_for_job(job)


@jobs_app.command("run")
def job_run_cmd(job_id: str = typer.Argument(...), workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    job = ExecutionService(workspace).run(job_id)
    console.print(f"Job: {job['id']} | State: {job['state']}")
    exit_for_job(job)


@jobs_app.command("resume")
def job_resume_cmd(job_id: str = typer.Argument(...), workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    job = ExecutionService(workspace).resume(job_id)
    console.print(f"Job: {job['id']} | State: {job['state']}")
    exit_for_job(job)


@jobs_app.command("cancel")
def job_cancel_cmd(job_id: str = typer.Argument(...), workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    ExecutionService(workspace).ledger.control(job_id, "cancel")
    console.print("Cancellation recorded; active worker stops at the next resource-monitor poll")


@jobs_app.command("pause")
def job_pause_cmd(job_id: str = typer.Argument(...), workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    ExecutionService(workspace).ledger.control(job_id, "pause")
    console.print("Pause recorded; completed stages are reusable, incomplete calculations restart as new attempts")


@projects_app.command("create")
def project_create_cmd(project_id: str = typer.Option(..., "--id"), title: str = typer.Option(..., "--title"),
    question: str = typer.Option(..., "--question"), hypothesis: list[str] = typer.Option([], "--hypothesis"),
    falsification: list[str] = typer.Option([], "--falsification"), workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    result = ExecutionService(workspace).ledger.add_project(ResearchProject(project_id=project_id, title=title, question=question, hypotheses=hypothesis, falsification_criteria=falsification))
    console.print(json.dumps(result, indent=2))


@projects_app.command("candidate")
def candidate_cmd(candidate_id: str = typer.Option(..., "--id"), project_id: str = typer.Option("local", "--project"),
    identity: str = typer.Option(..., "--identity"), name: str = typer.Option(..., "--name"),
    workspace: Path = typer.Option(Path.cwd(), "--workspace")):
    result = ExecutionService(workspace).ledger.add_candidate(Candidate(candidate_id=candidate_id, project_id=project_id, identity=identity, name=name))
    console.print(json.dumps(result, indent=2))


@app.command("serve")
def serve_cmd(workspace: Path = typer.Option(Path.cwd(), "--workspace"), port: int = typer.Option(8765, "--port", min=1024, max=65535)):
    """Start the scientist workspace on 127.0.0.1 only."""
    import uvicorn
    from acdl.ui.app import create_app
    uvicorn.run(create_app(workspace), host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    app()
