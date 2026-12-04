"""Parser for claude-tap style traces.

Each JSONL line is an API request/response pair intercepted by a proxy::

    {"timestamp": ..., "duration_ms": ..., "request": {...}, "response": {...}}

The request body follows the Anthropic Messages API shape (model,
messages, tools); the response carries content blocks and usage.
From every pair we synthesize one ``llm_call`` event plus one
``tool_call`` event for each ``tool_use`` block found in either the
request history or the response, so downstream rules see a flat
timeline.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import Event, EventKind, EventStatus, Session


def _text_of(content: Any) -> str:
    """Extract readable text from an Anthropic content field."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text":
                parts.append(block.get("text", ""))
            elif btype == "tool_use":
                parts.append(f"[tool_use: {block.get('name', '?')}]")
            elif btype == "tool_result":
                c = block.get("content")
                parts.append(f"[tool_result: {str(c)[:200]}]")
        return "\n".join(p for p in parts if p)
    return ""


def _collect_tool_calls(messages: list[dict], events: list[Event], ts: float | None) -> None:
    """Extract tool_use / tool_result pairs from message history."""
    results: dict[str, str] = {}
    for msg in messages:
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_result":
                tid = block.get("tool_use_id", "")
                c = block.get("content")
                if isinstance(c, list):
                    c = " ".join(b.get("text", "") for b in c if isinstance(b, dict))
                results[tid] = str(c or "")
            elif block.get("type") == "tool_use":
                events.append(
                    Event(
                        timestamp=ts,
                        kind=EventKind.TOOL_CALL,
                        name=block.get("name", ""),
                        tool_args=block.get("input", {}) or {},
                        meta={"tool_use_id": block.get("id", "")},
                    )
                )
    # attach results
    for e in events:
        if e.kind == EventKind.TOOL_CALL:
            tid = e.meta.get("tool_use_id", "")
            if tid in results:
                e.tool_result = results[tid]
                if _looks_like_error(results[tid]):
                    e.status = EventStatus.ERROR


def _looks_like_error(text: str) -> bool:
    lowered = text.lower()
    return any(
        sig in lowered
        for sig in ("error", "traceback", "exception", "exit code 1", "failed")
    )


def parse(path: Path) -> Session:
    events: list[Event] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            req = obj.get("request", {}) or {}
            resp = obj.get("response", {}) or {}
            ts = obj.get("timestamp")
            if isinstance(ts, str):
                ts = None  # keep epoch floats only; ISO strings are stored in meta
            usage = resp.get("usage", {}) or {}
            messages = req.get("messages", []) or []

            tool_events: list[Event] = []
            _collect_tool_calls(messages, tool_events, ts)
            events.extend(tool_events)

            events.append(
                Event(
                    timestamp=ts,
                    kind=EventKind.LLM_CALL,
                    name=req.get("model", resp.get("model", "")),
                    model=req.get("model", resp.get("model", "")),
                    duration_ms=obj.get("duration_ms"),
                    input_tokens=usage.get("input_tokens", 0),
                    output_tokens=usage.get("output_tokens", 0),
                    input_text=f"{len(messages)} messages",
                    output_text=_text_of(resp.get("content")),
                    meta={
                        "request_messages": messages,
                        "request_tools": req.get("tools", []),
                        "system": req.get("system", ""),
                    },
                )
            )
    return Session(events=events)
