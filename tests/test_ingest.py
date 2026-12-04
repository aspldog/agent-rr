from agent_rr.ingest import detect_format, load_session
from agent_rr.models import EventKind, EventStatus


def test_detect_claude_tap(sample_trace_path):
    assert detect_format(sample_trace_path) == "claude_tap"


def test_detect_hooks(hooks_trace_path):
    assert detect_format(hooks_trace_path) == "hooks"


def test_load_claude_tap_session(sample_trace_path):
    session = load_session(sample_trace_path)
    assert session.source == "claude_tap"
    llm = session.llm_calls()
    tools = session.tool_calls()
    assert len(llm) == 4
    assert len(tools) >= 3
    # error tool results are flagged
    assert any(t.status == EventStatus.ERROR for t in tools)
    # token accounting present
    assert llm[0].input_tokens == 1200
    # full request state preserved for replay
    assert "request_messages" in llm[0].meta


def test_load_hooks_session(hooks_trace_path):
    session = load_session(hooks_trace_path)
    kinds = {e.kind for e in session.events}
    assert EventKind.USER_PROMPT in kinds
    assert EventKind.TOOL_CALL in kinds
    tool = next(e for e in session.events if e.name == "Bash")
    assert tool.duration_ms == 3000
    assert tool.tool_args == {"command": "pytest"}


def test_seq_is_assigned(sample_trace_path):
    session = load_session(sample_trace_path)
    assert [e.seq for e in session.events] == list(range(len(session.events)))
