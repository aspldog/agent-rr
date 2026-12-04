"""Format autodetection and session loading entry point."""

from __future__ import annotations

import json
from pathlib import Path

from ..models import Session
from . import claude_tap, hooks_jsonl, otlp


def _iter_jsonl(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def detect_format(path: str | Path) -> str:
    """Sniff the trace format from the first parseable lines.

    Returns one of: ``claude_tap``, ``hooks``, ``otlp``, ``generic``.
    """
    path = Path(path)
    for obj in list(_iter_jsonl(path))[:5]:
        if "request" in obj and "response" in obj:
            return "claude_tap"
        if "hook" in obj or "hook_event_name" in obj or "hookEvent" in obj:
            return "hooks"
        if "spans" in obj or "resourceSpans" in obj:
            return "otlp"
        if "tool_name" in obj or "toolName" in obj:
            return "hooks"
    return "generic"


def load_session(path: str | Path) -> Session:
    """Parse a trace file into a normalized Session."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"trace file not found: {path}")
    fmt = detect_format(path)
    parser = {
        "claude_tap": claude_tap.parse,
        "hooks": hooks_jsonl.parse,
        "otlp": otlp.parse,
        "generic": hooks_jsonl.parse,
    }[fmt]
    session = parser(path)
    session.source = fmt
    for i, e in enumerate(session.events):
        e.seq = i
    return session
