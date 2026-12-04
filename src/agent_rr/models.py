"""Unified event model for agent traces.

Aligned with OpenTelemetry GenAI semantic conventions where practical:
every unit of work is an event with a kind, name, status, timing and
token accounting. Raw payloads are kept in ``meta`` so no information
is lost at the normalization boundary.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EventKind(str, Enum):
    USER_PROMPT = "user_prompt"
    LLM_CALL = "llm_call"
    TOOL_CALL = "tool_call"
    DECISION = "decision"
    ERROR = "error"


class EventStatus(str, Enum):
    OK = "ok"
    ERROR = "error"


class Event(BaseModel):
    """One normalized unit of agent work."""

    seq: int = 0
    timestamp: float | None = None
    kind: EventKind
    name: str = ""
    status: EventStatus = EventStatus.OK
    duration_ms: float | None = None
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    input_text: str = ""
    output_text: str = ""
    tool_args: dict[str, Any] = Field(default_factory=dict)
    tool_result: str = ""
    meta: dict[str, Any] = Field(default_factory=dict)

    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class Session(BaseModel):
    """A normalized trace session ready for analysis."""

    source: str = "unknown"
    events: list[Event] = Field(default_factory=list)

    def llm_calls(self) -> list[Event]:
        return [e for e in self.events if e.kind == EventKind.LLM_CALL]

    def tool_calls(self) -> list[Event]:
        return [e for e in self.events if e.kind == EventKind.TOOL_CALL]

    def total_tokens(self) -> int:
        return sum(e.tokens() for e in self.events)


# Rough USD price per 1M tokens (input, output). Extend freely.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-4": (15.0, 75.0),
    "claude-sonnet-4": (3.0, 15.0),
    "claude-haiku-4": (0.25, 1.25),
    "gpt-4o": (2.5, 10.0),
    "gpt-4o-mini": (0.15, 0.60),
}


def estimate_cost(events: list[Event]) -> float:
    """Best-effort cost estimate in USD."""
    cost = 0.0
    for e in events:
        if not e.model:
            continue
        base = e.model.split("/")[-1]
        for key, (pin, pout) in MODEL_PRICES.items():
            if base.startswith(key):
                cost += e.input_tokens / 1e6 * pin + e.output_tokens / 1e6 * pout
                break
    return cost
