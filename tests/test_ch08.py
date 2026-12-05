"""Chapter 8: deterministic, allowlist-only telemetry and the fixed-clock alert."""

import json
import tempfile
import unittest
from pathlib import Path

from desk.access import Denied
from desk.telemetry import (FIELDS, OUTCOMES, Clock, Telemetry, alert_lines,
                            count_python, count_sql, fixture)


class ExportTest(unittest.TestCase):
    def _export(self):
        tmp = tempfile.mkdtemp()
        telemetry, _ = fixture()
        out = telemetry.export(tmp)
        return (out / "events.jsonl").read_bytes(), (out / "traces.json").read_bytes()

    def test_two_runs_are_byte_identical(self):
        self.assertEqual(self._export(), self._export())

    def test_every_event_matches_its_span(self):
        events, traces = self._export()
        lines = [json.loads(line) for line in events.splitlines()]
        spans = json.loads(traces)["resourceSpans"][0]["scopeSpans"][0]["spans"]
        self.assertEqual(len(lines), 5)
        self.assertEqual([(e["trace_id"], e["span_id"]) for e in lines],
                         [(s["traceId"], s["spanId"]) for s in spans])
        self.assertEqual([e["action_id"] for e in lines], ["A81", "A82", "A83", "A84", "A85"])

    def test_langfuse_uses_the_same_field_table(self):
        from desk.observability import ALLOWED
        self.assertTrue(set(FIELDS) <= ALLOWED)

    def test_scratch_receipts_never_reuse_a71s(self):
        from desk.telemetry import Clock, Telemetry
        from desk.scenario import Lab
        lab = Lab(first_receipt=901)
        lab.seed("A81")
        self.assertEqual(lab.send("A81"), "D-901")

    def test_only_allowlisted_fields_leave(self):
        events, traces = self._export()
        for line in events.splitlines():
            self.assertEqual(set(json.loads(line)), set(FIELDS))
        self.assertNotIn(b"reply lost", events + traces)      # exception message dropped

    def test_planted_draft_text_and_exception_never_exported(self):
        t = Telemetry(Clock())

        def leak():
            raise Denied("Traceback: alice@example.com draft says 'call 555-0100'")

        self.assertEqual(t.attempt("A81", leak), "denied")
        tmp = Path(tempfile.mkdtemp())
        t.export(tmp)
        blob = (tmp / "events.jsonl").read_text() + (tmp / "traces.json").read_text()
        self.assertNotIn("555-0100", blob)
        self.assertNotIn("alice@example.com", blob)

    def test_unexpected_value_is_refused_even_under_python_O(self):
        t = Telemetry(Clock(), release="r13; DROP TABLE")
        with self.assertRaisesRegex(ValueError, "release"):
            t.attempt("A81", lambda: None)

    def test_fixture_never_touches_a71(self):
        events, traces = self._export()
        self.assertNotIn(b"A71", events + traces)

    def test_outcomes_are_from_the_allowed_set(self):
        telemetry, _ = fixture()
        self.assertTrue(all(e["outcome"] in OUTCOMES for e in telemetry.events))


class AlertTest(unittest.TestCase):
    def test_fixed_clock_transitions(self):
        self.assertEqual(alert_lines(), ["4 timeouts: quiet", "5 timeouts: FIRING",
                                         "after window: 0"])

    def test_lower_edge_is_excluded(self):
        telemetry, instants = fixture()
        first = instants[0]
        self.assertEqual(count_sql(telemetry.events, first + 300), 4)  # A81 exactly 300 s old
        self.assertEqual(count_python(telemetry.events, first + 300), 4)

    def test_future_events_are_not_counted(self):
        telemetry, instants = fixture()
        self.assertEqual(count_sql(telemetry.events, instants[0]), 1)   # only A81 so far
        self.assertEqual(count_python(telemetry.events, instants[0]), 1)

    def test_unrelated_outcomes_are_not_counted(self):
        telemetry, instants = fixture()
        for e in telemetry.events:
            e["outcome"] = "denied"
        self.assertEqual(count_sql(telemetry.events, instants[4]), 0)

    def test_counters_that_disagree_stop_the_run(self):
        from unittest import mock
        with mock.patch("desk.telemetry.count_python", lambda *a, **k: -1):
            with self.assertRaisesRegex(RuntimeError, "alert rule disagrees"):
                alert_lines()

    def test_other_environment_is_not_counted(self):
        telemetry, instants = fixture()
        self.assertEqual(count_sql(telemetry.events, instants[4], environment="production"), 0)


if __name__ == "__main__":
    unittest.main()
