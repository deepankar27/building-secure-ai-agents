"""Chapter 3: identity-scoped, current-only evidence."""

import unittest

from unittest import mock

from desk import trace
from desk.access import ADMIN, ALICE
from desk.agent import HANDOFF, apply
from desk.guides import eligible


class EligibilityTest(unittest.TestCase):
    def test_employee_sees_only_current_employee_guide(self):
        self.assertEqual([g.id for g in eligible(ALICE, "mac")], ["G17"])

    def test_admin_sees_admin_procedure(self):
        self.assertEqual([g.id for g in eligible(ADMIN, "mac")], ["G17", "G42"])

    def test_retired_guide_never_served(self):
        for subject in (ALICE, ADMIN):
            self.assertNotIn("G09", [g.id for g in eligible(subject, "mac")])



class RecheckTest(unittest.TestCase):
    def setUp(self):
        trace.start_run()
        self.state = dict(device="mac", symptom="connection drops after wake",
                          searched=False, evidence=[])

    def test_search_record_names_device_and_filter(self):
        apply({"action": "search_guides", "guide": ""}, self.state, ALICE)
        rec = trace.records()[-1]
        self.assertEqual(rec["device"], "mac")
        self.assertEqual(rec["filter"], {"lifecycle": "current", "groups": ["employees"]})

    def test_guide_pulled_between_search_and_cite_hands_off(self):
        apply({"action": "search_guides", "guide": ""}, self.state, ALICE)
        with mock.patch("desk.agent.eligible", return_value=[]):   # G17 withdrawn
            result = apply({"action": "cite_guide", "guide": "G17"}, self.state, ALICE)
        self.assertEqual(result, HANDOFF)
        self.assertEqual(trace.records()[-1]["reason"], "guide no longer current")


if __name__ == "__main__":
    unittest.main()
