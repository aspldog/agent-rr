"""agent-rr command line interface.

    agent-rr analyze trace.jsonl     diagnose failure patterns
    agent-rr stats   trace.jsonl     token / cost / tool stats
    agent-rr view    trace.jsonl     self-contained HTML timeline
    agent-rr replay  trace.jsonl --at 12 --patch fix.json
    agent-rr rules                   list available rules
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .ingest import detect_format, load_session
from .report import render_report, render_stats
from .replay import ReplayError, apply_patch, build_fork, diff_outputs, run_replay
from .rules import BUILTIN_RULES, RuleEngine
from .viewer import render_viewer

app = typer.Typer(
    name="agent-rr",
    help="rr for AI agents: diagnose failed agent sessions and fork-replay them from any checkpoint.",
    add_completion=False,
    no_args_is_help=True,
)


def _version(value: bool):
    if value:
        typer.echo(f"agent-rr {__version__}")
        raise typer.Exit()


@app.callback()
def main(version: Optional[bool] = typer.Option(None, "--version", "-V", callback=_version, is_eager=True)):
    pass


def _load(path: str):
    p = Path(path)
    if not p.exists():
        typer.echo(f"error: trace file not found: {path}", err=True)
        raise typer.Exit(2)
    return load_session(p)


@app.command()
def analyze(trace: str = typer.Argument(..., help="Path to a trace JSONL file.")):
    """Parse a trace and run the failure-pattern rules."""
    session = _load(trace)
    findings = RuleEngine(BUILTIN_RULES).run(session)
    typer.echo(render_report(session, findings))
    raise typer.Exit(1 if any(f.severity.value == "critical" for f in findings) else 0)


@app.command()
def stats(trace: str = typer.Argument(..., help="Path to a trace JSONL file.")):
    """Print token, cost and tool-frequency statistics."""
    session = _load(trace)
    typer.echo(render_stats(session))


@app.command()
def view(
    trace: str = typer.Argument(..., help="Path to a trace JSONL file."),
    out: str = typer.Option("agent-rr-view.html", "--out", "-o", help="Output HTML path."),
):
    """Generate a self-contained HTML timeline viewer."""
    session = _load(trace)
    findings = RuleEngine(BUILTIN_RULES).run(session)
    path = render_viewer(session, findings, out)
    typer.echo(f"viewer written to {path}")


@app.command()
def replay(
    trace: str = typer.Argument(..., help="Path to a trace JSONL file."),
    at: int = typer.Option(..., "--at", help="Checkpoint event seq (must be an llm_call)."),
    patch: Optional[str] = typer.Option(None, "--patch", help="JSON patch file to apply before replaying."),
    model: Optional[str] = typer.Option(None, "--model", help="Override the replay model."),
    api_key: Optional[str] = typer.Option(None, "--api-key", help="Anthropic API key (or ANTHROPIC_API_KEY)."),
    base_url: str = typer.Option("https://api.anthropic.com", "--base-url"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Build the fork and show the request without calling the API."),
):
    """Fork-replay from a checkpoint and diff against the original trajectory."""
    session = _load(trace)
    try:
        fork = build_fork(session, at)
        if patch:
            fork = apply_patch(fork, patch)
    except ReplayError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2)

    if dry_run:
        typer.echo(json.dumps({
            "checkpoint": fork.checkpoint_seq,
            "model": model or fork.model,
            "messages": len(fork.messages),
            "tools": len(fork.tools),
        }, indent=2))
        return

    try:
        result = run_replay(fork, model=model, api_key=api_key, base_url=base_url)
    except ReplayError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2)

    typer.echo(f"checkpoint #{result.checkpoint_seq} replayed with {result.model}")
    typer.echo(f"tokens: in={result.usage['input_tokens']} out={result.usage['output_tokens']}")
    typer.echo("")
    if result.diff:
        typer.echo(result.diff)
    else:
        typer.echo("outputs identical: the fork did not change the trajectory.")


@app.command()
def rules():
    """List available failure-pattern rules."""
    for r in BUILTIN_RULES:
        typer.echo(f"  {r.id:<20} {r.description}")


@app.command()
def detect(trace: str = typer.Argument(..., help="Path to a trace JSONL file.")):
    """Show which trace format was detected."""
    typer.echo(detect_format(trace))


if __name__ == "__main__":
    app()
