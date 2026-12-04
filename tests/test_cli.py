from typer.testing import CliRunner

from agent_rr.cli import app

runner = CliRunner()


def test_analyze_exit_code(sample_trace_path):
    result = runner.invoke(app, ["analyze", str(sample_trace_path)])
    # sample trace contains a critical loop finding
    assert result.exit_code == 1
    assert "agent loop" in result.output


def test_stats(sample_trace_path):
    result = runner.invoke(app, ["stats", str(sample_trace_path)])
    assert result.exit_code == 0
    assert "tool frequency" in result.output


def test_view_writes_html(sample_trace_path, tmp_path):
    out = tmp_path / "view.html"
    result = runner.invoke(app, ["view", str(sample_trace_path), "--out", str(out)])
    assert result.exit_code == 0
    html = out.read_text(encoding="utf-8")
    assert "__AGENT_RR_DATA__" not in html
    assert "agent-rr trace viewer" in html


def test_replay_dry_run(sample_trace_path):
    result = runner.invoke(app, ["replay", str(sample_trace_path), "--at", "2", "--dry-run"])
    assert result.exit_code == 0
    assert '"checkpoint": 2' in result.output


def test_rules_listing():
    result = runner.invoke(app, ["rules"])
    assert "loop" in result.output
    assert "context-pollution" in result.output
