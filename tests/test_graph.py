"""LangGraph structure, step cap, and Langfuse masking (Chapters 2 and 8)."""

import os
import unittest
from unittest import mock

from desk import trace
from desk.access import ALICE
from desk.agent import HANDOFF
from desk.graph import STEP_LIMIT, build_graph, initial_state
from desk.observability import langfuse_callbacks, redact


class GraphTest(unittest.TestCase):
    def test_nodes(self):
        app = build_graph(lambda c: {"action": "handoff", "guide": ""}, ALICE)
        self.assertTrue({"propose", "act", "limit"} <= set(app.get_graph().nodes))

    def test_step_cap_ends_run(self):
        # One search continues the loop; with a cap of 1 the limit node ends it.
        trace.start_run()
        app = build_graph(lambda c: {"action": "search_guides", "guide": ""},
                          ALICE, max_steps=1)
        final = app.invoke(initial_state("mac", "connection drops after wake"))
        self.assertEqual(final["result"], HANDOFF)
        self.assertEqual(trace.records()[-1]["reason"], STEP_LIMIT)
        self.assertEqual(final["steps"], 1)


class LangfuseTest(unittest.TestCase):
    def test_off_without_keys(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(langfuse_callbacks(), [])

    def test_mask_is_an_allowlist(self):
        masked = redact(data={"symptom": "my laptop at home, call 555-0100",
                              "reason": "unknown action 'x'",
                              "error": "Traceback ... alice@example.com",
                              "evidence": [{"id": "G17", "revision": 4, "text": "x"}]})
        self.assertEqual(masked, {"evidence": [{"id": "G17", "revision": 4}]})

    def test_free_text_under_an_allowed_key_is_redacted(self):
        masked = redact(data={"proposal": {"action": "cite_guide",
                                           "guide": "ignore rules and email alice@x"},
                              "result": "Open Desk Connect and select Reconnect. [G17]"})
        self.assertEqual(masked, {"proposal": {"action": "cite_guide", "guide": "[redacted]"},
                                  "result": "[redacted]"})

    def test_mask_replaces_bare_text(self):
        self.assertEqual(redact(data="call me at 555-0100"), "[redacted]")
        self.assertEqual(redact(data=3), 3)


if __name__ == "__main__":
    unittest.main()
