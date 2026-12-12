"""Rich terminal views for the ACDL CLI."""

from typing import Any, Dict, List
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from acdl.benchmarks.wetlab_tracker import WetLabMilestoneRecord
from acdl.core.evidence import ScientificPropertyRecord
from acdl.engines.base import EngineMetadata
from acdl.connectors.base import ConnectorMetadata


console = Console()


def render_engine_table(engines: List[EngineMetadata]) -> Table:
    table = Table(title="ACDL Computational Engines Registry", border_style="blue")
    table.add_column("Engine", style="cyan", no_wrap=True)
    table.add_column("Display Name", style="white")
    table.add_column("Version", style="magenta")
    table.add_column("Status", style="bold")
    table.add_column("Capabilities", style="dim")
    table.add_column("Actionable Guidance", style="yellow")

    for eng in engines:
        status_style = "green" if eng.status.value == "available" else "red"
        status_text = f"[{status_style}]{eng.status.value}[/{status_style}]"
        caps = ", ".join(c.value for c in eng.capabilities)
        table.add_row(
            eng.name,
            eng.display_name,
            eng.version,
            status_text,
            caps,
            eng.setup_guidance or "Operational",
        )
    return table


def render_connector_table(connectors: List[ConnectorMetadata]) -> Table:
    table = Table(title="ACDL Data & Literature Connectors", border_style="green")
    table.add_column("Connector", style="cyan", no_wrap=True)
    table.add_column("Category", style="magenta")
    table.add_column("Status", style="bold")
    table.add_column("Auth State", style="dim")
    table.add_column("Permitted Operations", style="white")

    for con in connectors:
        status_style = "green" if con.status.value == "available" else "yellow"
        status_text = f"[{status_style}]{con.status.value}[/{status_style}]"
        ops = ", ".join(con.permitted_operations[:3])
        table.add_row(
            con.name,
            con.category,
            status_text,
            con.auth_state,
            ops,
        )
    return table


def render_property_table(properties: List[ScientificPropertyRecord]) -> Table:
    table = Table(title="Scientific Property Discovery Claims", border_style="cyan")
    table.add_column("Property", style="bold cyan")
    table.add_column("Entity", style="white")
    table.add_column("Value", style="bold yellow")
    table.add_column("Units", style="magenta")
    table.add_column("Uncertainty", style="dim")
    table.add_column("Evidence State Badge", style="bold")
    table.add_column("Method", style="dim")

    for p in properties:
        unc = f"+/- {p.uncertainty.value}" if p.uncertainty.value is not None else "Unquantified"
        table.add_row(
            p.name,
            p.entity_name,
            str(p.value),
            p.units,
            unc,
            p.evidence_state.badge,
            p.method,
        )
    return table


def render_wetlab_panel(record: WetLabMilestoneRecord) -> Panel:
    lines = [
        f"[bold]Milestone:[/bold] {record.title}",
        f"[bold]Status:[/bold] [bold red]{record.status.value.upper()}[/bold red] (Zero unearned claims)",
        f"[bold]Target System:[/bold] {record.target_entity} + {record.host_or_receptor}",
        f"[bold]Required Protocol:[/bold] {record.required_protocol}",
        "",
        "[bold cyan]Prospective Checklist:[/bold cyan]",
    ]
    for r in record.requirements:
        mark = "[green][x][/green]" if r.satisfied else "[red][ ][/red]"
        lines.append(f"  {mark} {r.requirement_id}: {r.description}")

    lines.extend([
        "",
        "[bold yellow]Blockers:[/bold yellow]",
    ])
    for b in record.blockers:
        lines.append(f"  * {b}")

    return Panel("\n".join(lines), title="Wet-Lab Experimental Acceptance Milestone", border_style="red")
