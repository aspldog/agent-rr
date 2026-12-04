from agent_rr.ingest import load_session
from agent_rr.rules import BUILTIN_RULES, RuleEngine, Severity
from agent_rr.rules.builtin import (
    check_dead_tools,
    check_loop,
    check_token_spike,
)


def _run(rule_fn, session):
    return rule_fn(session)


def test_loop_detected(sample_trace_path):
    session = load_session(sample_trace_path)
    findings = check_loop(session)
    assert len(findings) == 1
    assert findings[0].rule_id == "loop"
    assert findings[0].severity == Severity.CRITICAL
    assert "read_file" in findings[0].title


def test_token_spike_detected(sample_trace_path):
    session = load_session(sample_trace_path)
    findings = check_token_spike(session)
    assert findings
    assert all(f.rule_id == "token-spike" for f in findings)


def test_dead_tool_detected(sample_trace_path):
    session = load_session(sample_trace_path)
    findings = check_dead_tools(session)
    # read_file fails every time -> critical; unused offered tools -> info
    assert any(f.severity == Severity.CRITICAL for f in findings)
    assert any(f.severity == Severity.INFO for f in findings)


def test_engine_sorts_by_severity(sample_trace_path):
    session = load_session(sample_trace_path)
    findings = RuleEngine(BUILTIN_RULES).run(session)
    severities = [f.severity for f in findings]
    assert Severity.CRITICAL in severities
    order = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.INFO: 2}
    assert [order[s] for s in severities] == sorted(order[s] for s in severities)


def test_clean_trace_has_no_critical(tmp_path):
    p = tmp_path / "clean.jsonl"
    p.write_text(
        '{"hook": "PostToolUse", "tool_name": "Read", "tool_input": {"p": 1}, "tool_response": "ok"}',
        encoding="utf-8",
    )
    session = load_session(p)
    findings = RuleEngine(BUILTIN_RULES).run(session)
    assert not any(f.severity == Severity.CRITICAL for f in findings)
