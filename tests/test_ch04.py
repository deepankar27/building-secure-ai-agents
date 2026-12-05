"""Chapter 4: protected inputs, scoped memory, and the dispatcher boundary."""

import unittest

from desk.access import ADMIN, ALICE, BOB
from desk.dispatch import Boundary
from desk.guides import model_context
from desk.privacy import G17_RECORD, Memory, minimize, project


class InputTest(unittest.TestCase):
    def test_projection_drops_attachment_and_text(self):
        self.assertEqual(project(G17_RECORD),
                         {"id": "G17", "revision": 4, "section": "After wake"})

    def test_hosted_context_has_no_employee_words(self):
        state = dict(device="mac", symptom="vpn drops after wake, call me on 555-0100",
                     searched=False, evidence=[])
        sent = minimize(model_context(state))
        self.assertNotIn("symptom", sent)
        self.assertNotIn("555-0100", str(sent))
        self.assertEqual(sent["symptom_category"], "connection")


class MemoryTest(unittest.TestCase):
    def test_state_stays_with_its_subject(self):
        m = Memory()
        m.save_draft(ALICE, "desk", "draft-A71")
        self.assertEqual(m.draft(ALICE, "desk"), "draft-A71")
        self.assertIsNone(m.draft(BOB, "desk"))

    def test_deletion_clears_draft_and_cache(self):
        m = Memory()
        m.save_draft(ALICE, "desk", "draft-A71")
        m.save_draft(BOB, "desk", "draft-B12")
        m.delete(ALICE, "desk")
        self.assertIsNone(m.draft(ALICE, "desk"))
        self.assertNotIn(Memory.key(ALICE, "desk"), m.cache)
        self.assertEqual(m.draft(BOB, "desk"), "draft-B12")


class BoundaryTest(unittest.TestCase):
    """Control tests: send proposals straight to the dispatcher, no model."""

    def test_disallowed_destination_denied_and_nothing_written(self):
        b = Boundary()
        out = b.dispatch({"operation": "create_ticket", "category": "connectivity",
                          "destination": "admin-desk"}, ALICE)
        self.assertEqual(out["status"], "denied")
        self.assertEqual(b.ledger, [])
        self.assertEqual(b.audit[-1]["boundary"], "proposed destination not permitted")
        self.assertEqual(b.audit[-1]["policy"], "policy-3")

    def test_allowed_proposal_still_passes(self):
        b = Boundary()
        out = b.dispatch({"operation": "create_ticket", "category": "connectivity"}, ALICE)
        self.assertEqual(out, {"status": "allowed", "destination": "internal-desk"})
        self.assertEqual(len(b.ledger), 1)

    def test_allowed_but_wrong_destination_is_ignored(self):
        b = Boundary()
        out = b.dispatch({"operation": "create_ticket", "category": "connectivity",
                          "destination": "hardware-desk"}, ALICE)
        self.assertEqual(out["destination"], "internal-desk")
        self.assertEqual(b.audit[-1]["note"], "proposed destination ignored")

    def test_admin_proposing_admin_desk_is_ignored_not_used(self):
        # admin-desk is permitted for an administrator, but the server resolves
        # the category itself, so the proposal still cannot pick the destination.
        b = Boundary()
        out = b.dispatch({"operation": "create_ticket", "category": "connectivity",
                          "destination": "admin-desk"}, ADMIN)
        self.assertEqual(out["destination"], "internal-desk")
        self.assertEqual(b.audit[-1]["note"], "proposed destination ignored")

    def test_unapproved_operation_denied(self):
        b = Boundary()
        out = b.dispatch({"operation": "close_ticket", "category": "connectivity"}, ADMIN)
        self.assertEqual(out["status"], "denied")
        self.assertEqual(b.ledger, [])

    def test_employee_message_does_not_reveal_the_boundary(self):
        b = Boundary()
        out = b.dispatch({"operation": "create_ticket", "category": "payroll"}, ALICE)
        self.assertNotIn("category", out["message"])


if __name__ == "__main__":
    unittest.main()
