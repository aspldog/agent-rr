import json

import pytest

from agent_rr.ingest import load_session
from agent_rr.replay import ReplayError, apply_patch, build_fork, diff_outputs


def test_build_fork_from_llm_call(sample_trace_path):
    session = load_session(sample_trace_path)
    llm_seq = session.llm_calls()[0].seq
    fork = build_fork(session, llm_seq)
    assert fork.messages
    assert fork.model.startswith("claude")
    assert len(fork.tools) == 4


def test_build_fork_rejects_non_llm(sample_trace_path):
    session = load_session(sample_trace_path)
    tool_seq = session.tool_calls()[0].seq
    with pytest.raises(ReplayError):
        build_fork(session, tool_seq)


def test_patch_replace_tool_result(sample_trace_path, tmp_path):
    session = load_session(sample_trace_path)
    llm = session.llm_calls()[1]  # contains tool_result tu_1
    fork = build_fork(session, llm.seq)
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({
        "op": "replace_tool_result",
        "tool_use_id": "tu_1",
        "content": "fixed contents of app.py",
    }), encoding="utf-8")
    fork = apply_patch(fork, patch)
    found = False
    for msg in fork.messages:
        content = msg.get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") == "tu_1":
                    assert block["content"] == "fixed contents of app.py"
                    found = True
    assert found


def test_diff_outputs_identical():
    assert diff_outputs("a\nb", "a\nb") == ""


def test_diff_outputs_changed():
    diff = diff_outputs("a\nb", "a\nc")
    assert "-b" in diff
    assert "+c" in diff
