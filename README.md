# Secure-Agent-Lab

Companion code for the book *Building Secure AI Agents*. It builds one
employee service-desk agent, chapter by chapter, from a bounded LangGraph loop
to a release you can pause. All data is synthetic; no real accounts are used.

```sh
git clone https://github.com/deepankar27/building-secure-ai-agents.git
cd building-secure-ai-agents
```

Status: covers **Chapters 2–9**. Agent framework: LangGraph. Observability: Langfuse.
Every command below was run on 2026-12-04; the self-test ends with OK.

## Set up (reproducible)

Python 3.12. Dependencies are pinned in `requirements.txt` (top level) and
`requirements.lock` (every transitive package).

```sh
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.lock
```

## Run

```sh
python3 desk_lab.py --self-test                 # ends with OK
python3 desk_lab.py --device mac                # Open Desk Connect and select Reconnect. [G17]
python3 -m desk.loop                            # Mac cites G17, Linux hands off
python3 desk_lab.py --message "vpn drops after wake"
python3 desk_lab.py --message "printer jam"
python3 desk_lab.py --device unknown
python3 desk_lab.py --device linux
python3 desk_lab.py access                      # alice: G17 / admin: G17, G42
python3 desk_lab.py --device mac --trace        # decision records (Chapter 2)
python3 -m unittest tests.test_ch03 -v          # Ch 3: eligibility + cite-time recheck
python3 desk_lab.py privacy                     # Ch 4: model fields, hosted fields, scoped memory
python3 -m unittest tests.test_ch04 -v          # Ch 4: projection, memory, dispatcher control tests
python3 desk_lab.py journey                     # Ch 5: handoff -> draft -> denied before confirm -> D-104
python3 desk_lab.py mcp                         # Ch 5: MCP 2025-11-25 over stdio; extra field denied; D-104 twice
python3 -m listings.delegation                  # Listing 2: C17 / wrong audience / I12
python3 -m listings.tool                        # Listing 3: allowed / tool binding denied / tool fields denied
python3 -m listings.approval                    # Listing 4: fresh approval required / tickets: 0
python3 desk_lab.py identity                    # Ch 5: delegated vs job access; audit row J4
python3 -m listings.recovery                    # Listing 5: pending: receipt unknown / receipt: D-104 / tickets: 1
python3 -m unittest tests.test_ch06 -v          # Ch 6: restart, separate-process recovery, two workers deliver once
python3 desk_lab.py eval                        # Ch 7: 20/20, 0 in 5, 0 duplicates, PASS (exit 0)
python3 desk_lab.py eval --blocked              # Ch 7: archived candidate 18/20, 1 in 5 -> HOLD (exit 1)
python3 desk_lab.py alerts --export evidence    # Ch 8: events.jsonl + traces.json (OTLP JSON), byte-identical per run
python3 desk_lab.py alerts                      # Ch 8: 4 timeouts: quiet / 5 timeouts: FIRING / after window: 0
python3 desk_lab.py release                     # Ch 9: manifest r13 approved; receipt lookup during a write pause
python3 desk_lab.py release --destination test-desk   # Ch 9: mismatch, exit 1
python3 desk_lab.py release --contract 4        # Ch 9: mismatch, exit 1
```

## Hosted model (Chapter 2)

The default decision function is scripted, so the self-test and the
"break the prototype" exercises are repeatable without a key. To let a hosted
model propose the action, keep the same vocabulary and pass `--provider`:

```sh
pip install anthropic
export ANTHROPIC_API_KEY=...
python3 desk_lab.py --device mac --provider anthropic --trace
```

`DESK_PROVIDER` / `DESK_MODEL` (or `--provider` / `--model`) choose the provider
and pin the exact model ID; every decision record stores both, plus latency and
token usage, so cost per run can be measured per model. The Anthropic default is
`claude-opus-5-5`; pick a different model per task only after it passes the
same acceptance cases. Tested 2026-11-28 with `anthropic==2.14.0` and
`claude-opus-5-5`: mac → G17, linux → handoff, unknown → device question,
"printer jam" → handoff (same results as the scripted selector; a hosted model
can still vary between runs). The OpenAI backend needs `DESK_MODEL` set and is
**untested** ([TEST THIS CODE]).

Since Chapter 4 the hosted call sends `minimize(context)`: the employee's
symptom text stays local and the provider gets `symptom_category` from the
local classifier (tested 2026-11-29 with `claude-opus-5-5`: mac → G17, linux →
handoff; context_fields `device, evidence, searched, symptom_category`).

The application still validates every proposal: an unknown action, an extra
field, or a guide outside this run's evidence does nothing. The employee gets
the staffed-support handoff and the decision record keeps the reason
(`verdict: rejected`). Reaching the step cap ends the same way, with reason
`step limit`.

## Langfuse tracing (Chapter 8)

Off by default. To send each run to Langfuse (Cloud or self-hosted):

```sh
export LANGFUSE_PUBLIC_KEY=pk-lf-...
export LANGFUSE_SECRET_KEY=sk-lf-...
export LANGFUSE_BASE_URL=https://your-langfuse.example   # only if self-hosted
python desk_lab.py --device mac
```

The graph's nodes appear as spans. Export is allowlist-only (`ALLOWED` in
`desk/observability.py`): every other field, including the employee's
`symptom`, rejection reasons and exception messages, is dropped, and a bare
string is replaced with `[redacted]`. [TEST THIS CODE] against a
live Langfuse project: tested here only with tracing off.

## Layout

| Path | Chapter | Role |
|---|---|---|
| `desk/graph.py` | 2 | the agent loop as a LangGraph `StateGraph` |
| `desk/loop.py` | 2 | `run()`: builds the graph and invokes it |
| `desk/observability.py` | 2, 8 | optional Langfuse callbacks, allowlist-only export |
| `desk/agent.py` | 2 | validate + dispatch (`apply`) |
| `desk/decisions.py` | 2 | scripted selector, cosine classifier |
| `desk/models.py` | 2 | provider-neutral hosted decision (`hosted_decision`) |
| `desk/trace.py` | 2 | decision records |
| `desk/guides.py` | 2–3 | catalog, identity-scoped `eligible`, `model_context` |
| `desk/access.py` | 2–3 | synthetic subjects `ALICE`, `BOB`, `ADMIN`; `Denied` |
| `desk/privacy.py` | 4 | allowlist projection, `minimize()` for hosted calls, tenant/subject/conversation memory |
| `desk/dispatch.py` | 4 | dispatcher boundary: fixed categories, server-resolved destination, restricted audit, test ledger |
| `desk/scenario.py` | 5 | `FIELDS`, `sandbox()`/`Lab`, the journey graph (LangGraph `interrupt()` for confirmation) |
| `desk/storage.py` | 5 | SQLite drafts, approvals, outbox; `edit()` bumps the revision; approval + outbox in one transaction |
| `desk/worker.py` | 5–6 | the only code that calls the provider: reload, re-resolve, re-check, send with the stored key |
| `desk/provider.py` | 5–6 | fake ticket provider in its own SQLite file; the key is the primary key, so one write per key even under races; receipts from D-104 |
| `desk/policy.py` | 5 | `require_tool()`: binding, contract revision 3, field list, write switch |
| `desk/mcp_server.py`, `desk/mcp_client.py` | 5 | minimal MCP stdio server/client (initialize, tools/list, tools/call) |
| `desk/business_apps.py`, `desk/identity_demo.py` | 5 | fake Salesforce/ServiceNow, fixture issuer with 60 s opaque tokens |
| `desk/evals.py` | 7 | 20 question fixtures, 5 denied-write cases, lost-reply + restart replay, hard-zero gate |
| `expected/blocked-release.json` | 7 | archived synthetic candidate (r12) with one unauthorized write |
| `desk/telemetry.py`, `desk/monitoring.sql` | 8 | allowlist events + OTLP spans, fixed clock, deterministic IDs, SQL rule + independent counter |
| `desk/release.py`, `expected/production-*.json` | 9 | portable manifest vs per-environment binding record (no secrets); write pause |
| `listings/` | 5–6 | Listings 2–5 exactly as printed |
| `tests/` | 2–9 | run by `--self-test` (Ch 7 includes tests that break a control on purpose) |

## License

MIT. See [LICENSE](LICENSE). The book text is not included in this repository.
