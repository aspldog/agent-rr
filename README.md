# agent-rr

**rr for AI agents** — diagnose failed agent sessions, then fork-replay them from any checkpoint.

`agent-rr` is a time-travel debugger for AI coding agents. It does not capture traffic of its own — instead it reads traces produced by existing tools ([claude-tap](https://github.com/liaohch3/claude-tap), Claude Code hooks, any OTLP/GenAI exporter), finds the failure patterns that make sessions go wrong, and lets you re-execute a session from any checkpoint with a modified context to answer the question every developer asks: *"if the tool had returned the right result here, would the agent have still wrecked 47 files?"*

## Why not another trace viewer?

Tools like claude-tap, agent-strace and Langfuse already solved *"seeing what the agent did"*. What they don't solve is *"understanding why it went wrong"*. agent-rr sits on top of the capture layer:

- **Diagnosis, not just display** — a rule engine detects the failure patterns the community keeps re-discovering by hand: tool-call loops, error strings swallowed as data, context bloat, dead tools.
- **Fork replay** — checkpoint the conversation state at any LLM call, patch the tool result or context, and re-run the call against the live model API. Then diff the forked trajectory against the original. `git bisect` for agent sessions.

## Install

```bash
pipx install agent-rr
# or
pip install agent-rr
```

Requires Python 3.10+.

## Usage

```bash
# diagnose a trace
agent-rr analyze ./traces/session.jsonl

# token / cost / tool-frequency stats
agent-rr stats ./traces/session.jsonl

# self-contained HTML timeline (zero deps, safe to share)
agent-rr view ./traces/session.jsonl --out report.html

# fork-replay from checkpoint #12 with a patched tool result
agent-rr replay ./traces/session.jsonl --at 12 --patch fix.json

# inspect the fork request without calling the API
agent-rr replay ./traces/session.jsonl --at 12 --dry-run
```

### Patch operations

```json
{ "op": "replace_tool_result", "tool_use_id": "tu_1", "content": "the real file contents" }
{ "op": "append_user_message", "content": "hint: the file is at src/app.py" }
{ "op": "replace_system", "content": "You are a careful agent..." }
```

Replay uses the Anthropic Messages API (`ANTHROPIC_API_KEY` or `--api-key`).

## Built-in failure patterns

| Rule | Severity | What it catches |
|------|----------|-----------------|
| `loop` | critical | same tool + identical args called ≥3 times — the agent is stuck |
| `context-pollution` | warning | an error string returned with status ok, so the model reads it as data |
| `token-spike` | warning | input tokens doubled between two calls — context bloat from a verbose tool |
| `dead-tool` | info / critical | tools offered but never used, or failing on every call |

## Supported trace formats

| Format | Detection |
|--------|-----------|
| claude-tap `trace.jsonl` | `request`/`response` pairs per line |
| Claude Code hooks JSONL | `hook` / `hook_event_name` fields |
| OTLP / GenAI spans | `spans` or `resourceSpans` |

Unknown formats fall back to a tolerant generic parser. Nothing is dropped — unrecognized fields are preserved in event metadata.

## Roadmap

- v0.2: LLM-assisted root-cause analysis on top of rule findings
- v0.2: trace → regression test generation (turn a failed session into a replayable eval case)
- v0.3: MCP server-side debugging (JSON-RPC over stdio interception)

## License

MIT
