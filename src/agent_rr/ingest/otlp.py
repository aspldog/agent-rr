"""Parser for OTLP / GenAI semantic-convention JSON traces.

Accepts either an OTLP ``resourceSpans`` payload or a flat
``{"spans": [...]}`` file. Span attributes follow the OTel GenAI
conventions (gen_ai.*) when present.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import Event, EventKind, EventStatus, Session


def _attr(attrs: list[dict] | dict, key: str) -> Any:
    if isinstance(attrs, dict):
        return attrs.get(key)
    for a in attrs or []:
        if a.get("key") == key:
            v = a.get("value", {})
            for t in ("stringValue", "intValue", "doubleValue", "boolValue"):
                if t in v:
                    return v[t]
    return None


def _span_to_event(span: dict) -> Event:
    attrs = span.get("attributes", [])
    name = span.get("name", "")
    kind = EventKind.DECISION
    if _attr(attrs, "gen_ai.operation.name") in ("chat", "generate_content") or "llm" in name.lower():
        kind = EventKind.LLM_CALL
    elif _attr(attrs, "gen_ai.tool.name") or "tool" in name.lower():
        kind = EventKind.TOOL_CALL

    status = EventStatus.OK
    if (span.get("status") or {}).get("code") == "STATUS_CODE_ERROR":
        status = EventStatus.ERROR

    start = span.get("startTimeUnixNano")
    end = span.get("endTimeUnixNano")
    duration_ms = None
    if isinstance(start, (int, str)) and isinstance(end, (int, str)):
        try:
            duration_ms = (int(end) - int(start)) / 1e6
        except (ValueError, TypeError):
            pass

    return Event(
        kind=kind,
        name=str(_attr(attrs, "gen_ai.tool.name") or name),
        status=status,
        duration_ms=duration_ms,
        model=str(_attr(attrs, "gen_ai.request.model") or ""),
        input_tokens=int(_attr(attrs, "gen_ai.usage.input_tokens") or 0),
        output_tokens=int(_attr(attrs, "gen_ai.usage.output_tokens") or 0),
        tool_args=_attr(attrs, "gen_ai.tool.call.arguments") or {},
        tool_result=str(_attr(attrs, "gen_ai.tool.call.result") or ""),
        meta={"span_id": span.get("spanId"), "trace_id": span.get("traceId")},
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
            spans = []
            if "spans" in obj:
                spans = obj["spans"]
            elif "resourceSpans" in obj:
                for rs in obj["resourceSpans"]:
                    for ss in rs.get("scopeSpans", []):
                        spans.extend(ss.get("spans", []))
            events.extend(_span_to_event(s) for s in spans)
    return Session(events=events)
