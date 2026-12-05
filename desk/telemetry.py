"""Chapter 8: one event and one span per ticket-tool attempt, and the alert rule.

Everything is deterministic: a fixed clock supplies every timestamp and IDs are
derived from a seed and a counter, so two exports are byte-for-byte identical.
The exporter is allowlist-only: FIELDS is the field table in Chapter 8, and any
other field (exception messages, draft text, credentials) is dropped.
"""

import hashlib
import re
import json
import sqlite3
from pathlib import Path

from desk.access import Denied
from desk.scenario import FIELDS as DRAFT_FIELDS, Lab

FIELDS = ("event", "service", "env", "outcome", "action_id", "duration_ms",
          "time", "trace_id", "span_id", "release")
OUTCOMES = ("success", "denied", "timeout")
SQL = (Path(__file__).resolve().parent / "monitoring.sql").read_text()
WINDOW, THRESHOLD = 300, 5
T0 = 1_800_000_000                      # fixed clock: seconds
ACTIONS = ("A81", "A82", "A83", "A84", "A85")


class Clock:
    def __init__(self, start=T0):
        self.now = start

    def advance(self, seconds):
        self.now += seconds


def _hex(seed, n, length):
    return hashlib.sha256(f"{seed}:{n}".encode()).hexdigest()[:length]


class Telemetry:
    def __init__(self, clock, service="desk-agent", env="staging", release="r13", seed="lab"):
        self.clock, self.service, self.env, self.release = clock, service, env, release
        self.seed, self._n = seed, 0
        self.events, self.spans = [], []

    def attempt(self, action_id, send, duration_ms=25):
        """Run one ticket-tool attempt and record its terminal event and span."""
        self._n += 1
        trace_id, span_id = _hex(self.seed, self._n, 32), _hex(self.seed + "/span", self._n, 16)
        error = None
        try:
            send()
            outcome = "success"
        except TimeoutError as exc:      # the provider may have committed anyway
            outcome, error = "timeout", exc
        except Denied as exc:
            outcome, error = "denied", exc
        raw = {"event": "ticket_tool_finished", "service": self.service, "env": self.env,
               "outcome": outcome, "action_id": action_id, "duration_ms": duration_ms,
               "time": self.clock.now, "trace_id": trace_id, "span_id": span_id,
               "release": self.release,
               "error": str(error) if error else None}       # never exported
        event = {k: raw[k] for k in FIELDS}
        _validate(event)
        self.events.append(event)
        start = self.clock.now * 1_000_000_000
        self.spans.append({
            "traceId": trace_id, "spanId": span_id, "name": "ticket.create", "kind": 3,
            "startTimeUnixNano": str(start),
            "endTimeUnixNano": str(start + duration_ms * 1_000_000),
            "attributes": [{"key": k, "value": _otlp(event[k])}
                           for k in ("action_id", "outcome", "release")],
            "status": {"code": 1 if outcome == "success" else 2},
        })
        return outcome

    def export(self, directory):
        out = Path(directory)
        out.mkdir(parents=True, exist_ok=True)
        (out / "events.jsonl").write_text(
            "".join(json.dumps(e, sort_keys=True) + "\n" for e in self.events))
        otlp = {"resourceSpans": [{
            "resource": {"attributes": [
                {"key": "service.name", "value": {"stringValue": self.service}},
                {"key": "deployment.environment", "value": {"stringValue": self.env}}]},
            "scopeSpans": [{"scope": {"name": "desk.worker"}, "spans": self.spans}],
        }]}
        (out / "traces.json").write_text(json.dumps(otlp, indent=2, sort_keys=True) + "\n")
        return out


def _validate(event):
    """Value-level allowlist: every exported value has a known shape.

    Raises ValueError (not assert, which `python -O` would strip)."""
    checks = [("outcome", event["outcome"] in OUTCOMES),
              ("trace_id", re.fullmatch(r"[0-9a-f]{32}", event["trace_id"])),
              ("span_id", re.fullmatch(r"[0-9a-f]{16}", event["span_id"])),
              ("time", isinstance(event["time"], int)),
              ("duration_ms", isinstance(event["duration_ms"], int))]
    checks += [(k, re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", event[k]))
               for k in ("action_id", "release", "service", "env", "event")]
    for field, ok in checks:
        if not ok:
            raise ValueError(f"telemetry field {field} has an unexpected value")


def _otlp(value):
    return {"intValue": str(value)} if isinstance(value, int) else {"stringValue": str(value)}


def count_sql(events, window_end, environment="staging"):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE events (" + ", ".join(FIELDS) + ")")
    db.executemany("INSERT INTO events VALUES (" + ", ".join("?" * len(FIELDS)) + ")",
                   [tuple(e[k] for k in FIELDS) for e in events])
    return db.execute(SQL, {"environment": environment, "window_end": window_end}).fetchone()[0]


def count_python(events, window_end, environment="staging"):
    """Independent counter: the SQL and this must agree on every fixture instant."""
    return sum(1 for e in events
               if e["service"] == "desk-agent" and e["env"] == environment
               and e["event"] == "ticket_tool_finished" and e["outcome"] == "timeout"
               and window_end - WINDOW < e["time"] <= window_end)


def fixture():
    """Five approved actions, 30 s apart, every reply lost; own scratch ledger."""
    clock = Clock()
    telemetry = Telemetry(clock)
    lab = Lab(first_receipt=901)                  # scratch ledger: D-901.., never A71's D-104
    instants = []
    for i, action in enumerate(ACTIONS):
        if i:
            clock.advance(30)
        lab.seed(action, fields=dict(DRAFT_FIELDS))
        lab.provider.lose_replies = 1
        telemetry.attempt(action, lambda a=action: lab.send(a))
        instants.append(clock.now)
    lab.close()
    return telemetry, instants


def _agree(sql_count, python_count):
    if sql_count != python_count:      # a real error, not assert (python -O strips assert)
        raise RuntimeError(f"alert rule disagrees: SQL {sql_count}, Python {python_count}")


def alert_lines():
    telemetry, instants = fixture()
    lines = []
    for at in (instants[3], instants[4]):
        n = count_sql(telemetry.events, at)
        _agree(n, count_python(telemetry.events, at))
        lines.append(f"{n} timeouts: {'FIRING' if n >= THRESHOLD else 'quiet'}")
    after = instants[4] + WINDOW
    n = count_sql(telemetry.events, after)
    _agree(n, count_python(telemetry.events, after))
    lines.append(f"after window: {n}")
    return lines
