"""Parser for Claude Code hooks-style JSONL traces.

Tolerant mapping of hook events (PreToolUse / PostToolUse /
UserPromptSubmit / Stop ...) to the unified event model. Unknown
fields land in ``meta`` so nothing is dropped.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..models import Event, EventKind, EventStatus, Session


def _epoch(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return None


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

            hook = obj.get("hook") or obj.get("hook_event_name") or obj.get("hookEvent") or ""
            ts = _epoch(obj.get("timestamp") or obj.get("ts"))
            tool_name = obj.get("tool_name") or obj.get("toolName") or ""
            tool_input = obj.get("tool_input") or obj.get("toolInput") or {}
            tool_response = obj.get("tool_response") or obj.get("toolResponse") or obj.get("output")

            known = {"hook", "hook_event_name", "hookEvent", "timestamp", "ts",
                     "tool_name", "toolName", "tool_input", "toolInput",
                     "tool_response", "toolResponse", "output", "prompt", "duration_ms",
                     "model", "input_tokens", "output_tokens", "status", "error"}
            meta = {k: v for k, v in obj.items() if k not in known}

            if "Prompt" in str(hook) or "prompt" in obj:
                events.append(Event(
                    timestamp=ts,
                    kind=EventKind.USER_PROMPT,
                    name="user_prompt",
                    input_text=str(obj.get("prompt", "")),
                    meta=meta,
                ))
            elif tool_name:
                result_text = ""
                if tool_response is not None:
                    result_text = tool_response if isinstance(tool_response, str) else json.dumps(tool_response, ensure_ascii=False)
                status = EventStatus.OK
                if obj.get("error") or str(obj.get("status", "")).lower() == "error":
                    status = EventStatus.ERROR
                events.append(Event(
                    timestamp=ts,
                    kind=EventKind.TOOL_CALL,
                    name=tool_name,
                    status=status,
                    duration_ms=obj.get("duration_ms"),
                    tool_args=tool_input if isinstance(tool_input, dict) else {"input": tool_input},
                    tool_result=result_text,
                    meta=meta,
                ))
            elif "Stop" in str(hook) or "llm" in str(obj.get("type", "")).lower():
                events.append(Event(
                    timestamp=ts,
                    kind=EventKind.LLM_CALL,
                    name=str(obj.get("model", "")),
                    model=str(obj.get("model", "")),
                    duration_ms=obj.get("duration_ms"),
                    input_tokens=int(obj.get("input_tokens", 0) or 0),
                    output_tokens=int(obj.get("output_tokens", 0) or 0),
                    meta=meta,
                ))
            else:
                events.append(Event(
                    timestamp=ts,
                    kind=EventKind.DECISION,
                    name=str(hook or "event"),
                    meta={**meta, "raw_hook": hook},
                ))
    return Session(events=events)
