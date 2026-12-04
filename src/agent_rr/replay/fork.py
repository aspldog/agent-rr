"""Checkpoint fork and replay against a live model API.

The idea borrows from Mozilla rr: snapshot the conversation state at
any LLM call, modify what the agent would have seen (tool results,
extra context), then re-execute the call and compare what happened.

MVP scope: Anthropic Messages API, non-streaming, one fork at a time.
"""

from __future__ import annotations

import difflib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..models import EventKind, Session

DEFAULT_BASE_URL = "https://api.anthropic.com"
DEFAULT_MODEL = "claude-sonnet-4-5"


@dataclass
class Fork:
    """State snapshot at a checkpoint event."""

    checkpoint_seq: int
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] = field(default_factory=list)
    system: Any = ""
    model: str = ""
    original_output: str = ""


@dataclass
class ReplayResult:
    checkpoint_seq: int
    model: str
    original_output: str
    replayed_output: str
    diff: str
    usage: dict[str, int]


class ReplayError(RuntimeError):
    pass


def build_fork(session: Session, at_seq: int) -> Fork:
    """Reconstruct the request state at the checkpoint LLM call."""
    for e in session.events:
        if e.seq == at_seq:
            if e.kind != EventKind.LLM_CALL:
                raise ReplayError(f"event #{at_seq} is a {e.kind.value}, not an llm_call")
            messages = e.meta.get("request_messages")
            if not messages:
                raise ReplayError(
                    f"event #{at_seq} has no stored request messages "
                    "(only claude-tap format traces carry full request state)"
                )
            return Fork(
                checkpoint_seq=at_seq,
                messages=list(messages),
                tools=e.meta.get("request_tools", []) or [],
                system=e.meta.get("system", ""),
                model=e.model,
                original_output=e.output_text,
            )
    raise ReplayError(f"no event with seq {at_seq}")


def apply_patch(fork: Fork, patch_file: str | Path) -> Fork:
    """Apply a JSON patch to the fork state.

    Supported patch operations::

        {"op": "replace_tool_result", "tool_use_id": "...", "content": "..."}
        {"op": "append_user_message", "content": "..."}
        {"op": "replace_system", "content": "..."}
    """
    patch = json.loads(Path(patch_file).read_text(encoding="utf-8"))
    op = patch.get("op")
    if op == "replace_tool_result":
        tid = patch.get("tool_use_id")
        for msg in fork.messages:
            content = msg.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") == tid:
                        block["content"] = patch.get("content", "")
                        return fork
        raise ReplayError(f"tool_use_id {tid} not found in checkpoint messages")
    elif op == "append_user_message":
        fork.messages.append({"role": "user", "content": patch.get("content", "")})
    elif op == "replace_system":
        fork.system = patch.get("content", "")
    else:
        raise ReplayError(f"unknown patch op: {op}")
    return fork


def _text_from_response(resp: dict) -> str:
    parts = []
    for block in resp.get("content", []) or []:
        if isinstance(block, dict):
            if block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                parts.append(f"[tool_use: {block.get('name')} {json.dumps(block.get('input', {}), ensure_ascii=False)}]")
    return "\n".join(parts)


def run_replay(
    fork: Fork,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 120.0,
) -> ReplayResult:
    """Execute one fork against the live API and diff the outputs."""
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ReplayError("no API key: pass --api-key or set ANTHROPIC_API_KEY")
    use_model = model or fork.model or DEFAULT_MODEL

    body: dict[str, Any] = {
        "model": use_model,
        "max_tokens": 4096,
        "messages": fork.messages,
    }
    if fork.tools:
        body["tools"] = fork.tools
    if fork.system:
        body["system"] = fork.system

    resp = httpx.post(
        f"{base_url.rstrip('/')}/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json=body,
        timeout=timeout,
    )
    if resp.status_code != 200:
        raise ReplayError(f"API error {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    replayed = _text_from_response(data)
    usage = data.get("usage", {}) or {}
    return ReplayResult(
        checkpoint_seq=fork.checkpoint_seq,
        model=use_model,
        original_output=fork.original_output,
        replayed_output=replayed,
        diff=diff_outputs(fork.original_output, replayed),
        usage={"input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)},
    )


def diff_outputs(original: str, replayed: str) -> str:
    """Unified diff between the original trajectory output and the fork."""
    diff = difflib.unified_diff(
        original.splitlines(),
        replayed.splitlines(),
        fromfile="original",
        tofile="replayed",
        lineterm="",
    )
    return "\n".join(diff)
