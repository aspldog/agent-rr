"""Text report rendering for CLI output."""

from __future__ import annotations

from collections import Counter

from .models import EventKind, Session, estimate_cost
from .rules import Finding, Severity

_SEVERITY_ICON = {
    Severity.CRITICAL: "[CRIT]",
    Severity.WARNING: "[WARN]",
    Severity.INFO: "[info]",
}


def render_stats(session: Session) -> str:
    lines: list[str] = []
    lines.append(f"source format : {session.source}")
    lines.append(f"events        : {len(session.events)}")
    lines.append(f"llm calls     : {len(session.llm_calls())}")
    lines.append(f"tool calls    : {len(session.tool_calls())}")
    lines.append(f"total tokens  : {session.total_tokens():,}")
    cost = estimate_cost(session.events)
    if cost:
        lines.append(f"est. cost     : ${cost:.4f}")

    freq = Counter(t.name for t in session.tool_calls())
    if freq:
        lines.append("")
        lines.append("tool frequency:")
        for name, count in freq.most_common(10):
            lines.append(f"  {count:>5}  {name}")

    models = Counter(e.model for e in session.llm_calls() if e.model)
    if models:
        lines.append("")
        lines.append("models:")
        for name, count in models.most_common():
            lines.append(f"  {count:>5}  {name}")
    return "\n".join(lines)


def render_report(session: Session, findings: list[Finding]) -> str:
    lines = [render_stats(session), "", f"diagnosis ({len(findings)} findings):"]
    if not findings:
        lines.append("  no failure patterns detected.")
        return "\n".join(lines)
    for f in findings:
        icon = _SEVERITY_ICON[f.severity]
        lines.append(f"  {icon} {f.title}")
        lines.append(f"        {f.detail}")
        if f.event_seqs:
            lines.append(f"        events: {f.event_seqs[:10]}")
    lines.append("")
    lines.append("next step: run `agent-rr view <trace>` to inspect the timeline,")
    lines.append("or `agent-rr replay <trace> --at <seq>` to fork-replay from a checkpoint.")
    return "\n".join(lines)


def session_to_viewer_json(session: Session, findings: list[Finding]) -> dict:
    """Payload embedded into the self-contained HTML viewer."""
    return {
        "source": session.source,
        "stats": {
            "events": len(session.events),
            "llm_calls": len(session.llm_calls()),
            "tool_calls": len(session.tool_calls()),
            "total_tokens": session.total_tokens(),
            "cost_usd": round(estimate_cost(session.events), 4),
        },
        "events": [
            {
                "seq": e.seq,
                "kind": e.kind.value,
                "name": e.name,
                "status": e.status.value,
                "duration_ms": e.duration_ms,
                "input_tokens": e.input_tokens,
                "output_tokens": e.output_tokens,
                "input_text": e.input_text[:2000],
                "output_text": e.output_text[:2000],
                "tool_args": e.tool_args,
                "tool_result": e.tool_result[:4000],
            }
            for e in session.events
        ],
        "findings": [
            {
                "rule_id": f.rule_id,
                "severity": f.severity.value,
                "title": f.title,
                "detail": f.detail,
                "event_seqs": f.event_seqs,
            }
            for f in findings
        ],
    }
