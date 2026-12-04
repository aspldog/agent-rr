"""Built-in failure-pattern rules.

These encode the debugging checklist the agent community keeps
re-discovering by hand:

- loops: same tool + same args, again and again
- context pollution: an error string swallowed as data
- token spikes: sudden context bloat between two calls
- dead tools: offered but never used, or failing every time
"""

from __future__ import annotations

import json
import re

from ..models import EventKind, EventStatus, Session
from .engine import Finding, Rule, Severity

ERROR_PATTERN = re.compile(
    r"(error|exception|traceback|exit code [1-9]|command failed|not found|denied)",
    re.IGNORECASE,
)


def _canon_args(args: dict) -> str:
    try:
        return json.dumps(args, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(args)


def check_loop(session: Session, threshold: int = 3) -> list[Finding]:
    """Same tool invoked with identical arguments >= threshold times."""
    groups: dict[tuple[str, str], list[int]] = {}
    for e in session.tool_calls():
        key = (e.name, _canon_args(e.tool_args))
        groups.setdefault(key, []).append(e.seq)
    findings = []
    for (name, args), seqs in groups.items():
        if len(seqs) >= threshold:
            findings.append(Finding(
                rule_id="loop",
                severity=Severity.CRITICAL,
                title=f"agent loop: '{name}' called {len(seqs)}x with identical args",
                detail=(
                    f"Tool '{name}' was invoked {len(seqs)} times with the same "
                    f"arguments ({args[:120]}). The agent is stuck and does not "
                    "notice. Cap the retry budget or vary the input."
                ),
                event_seqs=seqs,
            ))
    return findings


def check_context_pollution(session: Session) -> list[Finding]:
    """Tool returned an error string but status was ok -> model reads it as data."""
    findings = []
    for e in session.tool_calls():
        if e.status == EventStatus.OK and e.tool_result and ERROR_PATTERN.search(e.tool_result):
            findings.append(Finding(
                rule_id="context-pollution",
                severity=Severity.WARNING,
                title=f"possible swallowed error in '{e.name}' result",
                detail=(
                    f"Tool '{e.name}' (event #{e.seq}) returned text that looks like "
                    "an error, but the call was marked successful. The model may "
                    f"treat it as valid data. Snippet: {e.tool_result[:160]}"
                ),
                event_seqs=[e.seq],
            ))
    return findings


def check_token_spike(session: Session, ratio: float = 2.0, min_delta: int = 2000) -> list[Finding]:
    """Input tokens jumping >= ratio between consecutive LLM calls."""
    findings = []
    calls = session.llm_calls()
    for prev, cur in zip(calls, calls[1:]):
        if prev.input_tokens <= 0:
            continue
        delta = cur.input_tokens - prev.input_tokens
        if delta >= min_delta and cur.input_tokens >= prev.input_tokens * ratio:
            findings.append(Finding(
                rule_id="token-spike",
                severity=Severity.WARNING,
                title=f"context bloat: input tokens jumped {prev.input_tokens} -> {cur.input_tokens}",
                detail=(
                    f"Between event #{prev.seq} and #{cur.seq} the prompt grew by "
                    f"{delta} tokens ({cur.input_tokens / max(prev.input_tokens, 1):.1f}x). "
                    "A tool probably dumped too much data into the context."
                ),
                event_seqs=[prev.seq, cur.seq],
            ))
    return findings


def check_dead_tools(session: Session) -> list[Finding]:
    """Tools offered to the model but never called, or always failing."""
    offered: set[str] = set()
    for e in session.llm_calls():
        for t in e.meta.get("request_tools", []) or []:
            if isinstance(t, dict) and t.get("name"):
                offered.add(t["name"])
            elif isinstance(t, str):
                offered.add(t)
    called = [t.name for t in session.tool_calls()]
    findings = []
    for name in sorted(offered - set(called)):
        findings.append(Finding(
            rule_id="dead-tool",
            severity=Severity.INFO,
            title=f"tool '{name}' was available but never used",
            detail=(
                "It still occupies context window on every call. Consider dropping "
                "it from the tool list."
            ),
        ))
    always_failing: dict[str, list[int]] = {}
    for t in session.tool_calls():
        if t.status == EventStatus.ERROR:
            always_failing.setdefault(t.name, []).append(t.seq)
    for name, seqs in always_failing.items():
        total = sum(1 for t in session.tool_calls() if t.name == name)
        if total and len(seqs) == total and total >= 2:
            findings.append(Finding(
                rule_id="dead-tool",
                severity=Severity.CRITICAL,
                title=f"tool '{name}' failed {total}/{total} times",
                detail="Every invocation errored. The tool is effectively dead weight.",
                event_seqs=seqs,
            ))
    return findings


BUILTIN_RULES = [
    Rule(id="loop", description="detect tool-call loops with identical args", check=check_loop),
    Rule(id="context-pollution", description="error strings swallowed as data", check=check_context_pollution),
    Rule(id="token-spike", description="sudden input-token growth between calls", check=check_token_spike),
    Rule(id="dead-tool", description="tools unused or always failing", check=check_dead_tools),
]
