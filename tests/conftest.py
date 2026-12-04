import json
from pathlib import Path

import pytest


@pytest.fixture()
def sample_trace_path() -> Path:
    return Path(__file__).parent.parent / "examples" / "sample_trace.jsonl"


@pytest.fixture()
def hooks_trace_path(tmp_path) -> Path:
    events = [
        {"hook": "UserPromptSubmit", "timestamp": 1.0, "prompt": "fix the bug"},
        {"hook": "PostToolUse", "timestamp": 2.0, "tool_name": "Read",
         "tool_input": {"path": "a.py"}, "tool_response": "contents of a.py",
         "duration_ms": 50},
        {"hook": "PostToolUse", "timestamp": 3.0, "tool_name": "Bash",
         "tool_input": {"command": "pytest"}, "tool_response": "1 passed",
         "duration_ms": 3000},
    ]
    p = tmp_path / "hooks.jsonl"
    p.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    return p
