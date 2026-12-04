# agent-rr

**rr for AI agents** — diagnose failed agent sessions, then fork-replay them from any checkpoint.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-22%20passing-brightgreen.svg)]()

## The problem

AI coding agents are black boxes in production. When an agent calls a failing tool four times with the same arguments, swallows an error string as if it were data, or quietly rewrites 47 files you never asked it to touch — you are left reading raw JSONL scrollback trying to reconstruct *why*.

Existing tools ([claude-tap](https://github.com/liaohch3/claude-tap), [agent-strace](https://github.com/Siddhant-K-code/agent-trace), Langfuse, OTel exporters) solved the **capture** problem: they record what the agent did. But capture is not understanding. None of them tell you *where the session went wrong*, and none let you answer the counterfactual every developer actually wants answered:

> *"If the tool had returned the right result at step 12, would the agent still have gone off the rails?"*

`agent-rr` is built for that question. It sits **on top of the capture layer** — it reads the traces those tools already produce and adds the two missing pieces:

1. **Diagnosis** — a rule engine detects the failure patterns the community keeps re-discovering by hand: tool-call loops, error strings swallowed as data, context bloat, dead tools.
2. **Fork replay** — checkpoint the conversation state at any LLM call, patch the tool result or context, re-run the call against the live model API, and diff the forked trajectory against the original. Think `git bisect`, or Mozilla `rr`, for agent sessions.

## Install

```bash
pipx install agent-rr
# or
pip install agent-rr
```

Requires Python 3.10+. No other setup: there is no proxy to run, no hook to install, no config file.

## Quickstart

```bash
# diagnose a trace produced by claude-tap / Claude Code hooks / any OTLP exporter
agent-rr analyze ./traces/session.jsonl

# token / cost / tool-frequency stats
agent-rr stats ./traces/session.jsonl

# self-contained HTML timeline (zero deps, safe to email or share)
agent-rr view ./traces/session.jsonl --out report.html

# fork-replay from checkpoint #12 with a patched tool result
agent-rr replay ./traces/session.jsonl --at 12 --patch fix.json

# inspect the fork request without calling the API
agent-rr replay ./traces/session.jsonl --at 12 --dry-run
```

Sample output of `analyze` on a stuck session:

```
diagnosis (6 findings):
  [CRIT] tool 'read_file' failed 4/4 times
  [CRIT] agent loop: 'read_file' called 4x with identical args
  [WARN] context bloat: input tokens jumped 3100 -> 7200
  [info] tool 'list_dir' was available but never used
  ...
```

## Patch operations

The `--patch` file describes how to alter what the agent would have seen at the checkpoint:

```json
{ "op": "replace_tool_result", "tool_use_id": "tu_1", "content": "the real file contents" }
{ "op": "append_user_message", "content": "hint: the file is at src/app.py" }
{ "op": "replace_system", "content": "You are a careful agent..." }
```

Replay uses the Anthropic Messages API (`ANTHROPIC_API_KEY` env var or `--api-key`). The original and replayed outputs are shown as a unified diff — if the outputs are identical, the fork proves the failure was downstream of the checkpoint, not caused by it.

## How it works

```
 trace files (claude-tap / hooks / OTLP)
        |
   ingest + normalize   -> unified event model (OTel GenAI-aligned), SQLite
        |
   rule engine          -> loop / context-pollution / token-spike / dead-tool findings
        |
   +--------------------+--------------------+
   |                    |                    |
 CLI report      HTML timeline viewer   fork replay (Anthropic Messages API)
```

- **Ingest, never capture.** agent-rr deliberately ships no proxy, hook or SDK. It reuses the formats the ecosystem already produces, so it improves those tools instead of competing with them.
- **Nothing is dropped.** Unknown trace fields are preserved in event metadata end-to-end.

## Built-in failure patterns

| Rule | Severity | What it catches |
|------|----------|-----------------|
| `loop` | critical | same tool + identical args called ≥3 times — the agent is stuck and doesn't notice |
| `context-pollution` | warning | an error string returned with status ok, so the model reads it as valid data |
| `token-spike` | warning | input tokens doubled between two calls — context bloat from a verbose tool |
| `dead-tool` | info / critical | tools offered but never used (wasting context), or failing on every call |

Rules are plain Python functions over the normalized event model; contributing a new one is a few lines and a test.

## Supported trace formats

| Format | Detection |
|--------|-----------|
| claude-tap `trace.jsonl` | `request`/`response` pairs per line |
| Claude Code hooks JSONL | `hook` / `hook_event_name` fields |
| OTLP / GenAI spans | `spans` or `resourceSpans` |

Unknown formats fall back to a tolerant generic parser.

## Development

```bash
git clone https://github.com/aspldog/agent-rr.git
cd agent-rr
pip install -e .[dev]
pytest
```

## Roadmap

- **v0.2** — LLM-assisted root-cause analysis on top of rule findings
- **v0.2** — trace → regression test generation: turn a failed session into a replayable eval case
- **v0.3** — MCP server-side debugging (JSON-RPC over stdio interception)

## Contributing

Issues and pull requests are welcome. New failure-pattern rules are the most valuable contribution: if you have debugged an agent failure mode that is not yet detected, open an issue with an anonymized trace.

## License

[MIT](LICENSE)
