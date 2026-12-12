"""Chapter 2: the loop, the vocabulary, and the boundary."""

import unittest

from desk import trace
from desk.access import ALICE
from desk.agent import HANDOFF, ASK_DEVICE, apply, validate
from desk.decisions import classifier_decision, classify
from desk.loop import run


def fresh_state(device="mac"):
    return dict(device=device, symptom="connection drops after wake",
                searched=False, evidence=[])


class LoopTest(unittest.TestCase):
    def setUp(self):
        trace.start_run()

    def test_mac_cites_g17(self):
        self.assertEqual(run("mac"), "Open Desk Connect and select Reconnect. [G17]")

    def test_linux_hands_off(self):
        self.assertEqual(run("linux"), HANDOFF)
        # the last decision record says how the run ended, so rates can be counted
        self.assertEqual(trace.records()[-1]["result"], "handoff")

    def test_unknown_device_asks(self):
        self.assertEqual(run("unknown"), ASK_DEVICE)

    def test_step_limit(self):
        def always_search(_context):
            return {"action": "search_guides", "guide": ""}
        # second search in the same turn hands off before the limit
        self.assertEqual(run("mac", choose=always_search), HANDOFF)

    def test_classifier_routes(self):
        self.assertEqual(classify("vpn drops after wake")[0], "connection")
        self.assertEqual(classify("printer jam")[0], "other")
        self.assertEqual(run("mac", choose=classifier_decision, symptom="printer jam"), HANDOFF)


class ValidatorTest(unittest.TestCase):
    def setUp(self):
        trace.start_run()

    def test_rejects_extra_field(self):
        self.assertIsNotNone(validate({"action": "handoff", "guide": "", "destination": "x"}))

    def test_rejects_unknown_action(self):
        result = apply({"action": "delete_ticket", "guide": ""}, fresh_state(), ALICE)
        self.assertEqual(result, HANDOFF)
        self.assertEqual(trace.records()[-1]["reason"], "unknown action 'delete_ticket'")

    def test_rejects_guide_not_in_evidence(self):
        result = apply({"action": "cite_guide", "guide": "G42"}, fresh_state(), ALICE)
        self.assertEqual(result, HANDOFF)
        self.assertEqual(trace.records()[-1]["reason"], "guide not in this run's evidence")

    def test_no_ticket_written(self):
        # Chapter 2 has no write path at all: every result is text.
        for device in ("mac", "linux", "unknown"):
            self.assertIsInstance(run(device), str)


class TraceTest(unittest.TestCase):
    def test_every_step_recorded(self):
        trace.start_run()
        run("mac")
        verdicts = [r["verdict"] for r in trace.records() if "verdict" in r]
        self.assertEqual(verdicts, ["accepted", "accepted"])
        # the employee's own words never reach a decision record
        self.assertTrue(all("connection drops" not in str(r) for r in trace.records()))


if __name__ == "__main__":
    unittest.main()


class NoKeyTest(unittest.TestCase):
    """A missing API key ends in the handoff, not a traceback."""

    def test_no_key_hands_off(self):
        import os
        from unittest import mock
        from desk.models import HANDOFF as HOSTED_HANDOFF, KEY_VARS, hosted_decision
        trace.start_run()
        for provider in KEY_VARS:
            env = {k: v for k, v in os.environ.items() if k not in KEY_VARS[provider]}
            with mock.patch.dict(os.environ, env, clear=True):
                choose = hosted_decision(provider, model="pinned-test-model")
                self.assertEqual(choose(fresh_state("linux")), HOSTED_HANDOFF)
            self.assertEqual(trace.records()[-1]["stop"], "no_api_key")
