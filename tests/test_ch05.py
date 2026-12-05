"""Chapter 5: identities, the reviewed tool contract, and approval bound to a revision."""

import unittest
from unittest import mock

from desk import policy
from desk.access import ALICE, BOB, Denied
from desk.business_apps import CASE, INCIDENT
from desk.identity_demo import IdentityLab, TOKEN_LIFETIME, outcome
from desk.mcp_client import demo
from desk.policy import require_tool
from desk.scenario import FIELDS, Lab, build_journey, resume
from desk.storage import edit


class JourneyTest(unittest.TestCase):
    def test_no_write_before_confirmation_then_one_receipt(self):
        lab = Lab()
        app = build_journey(lab)
        config = {"configurable": {"thread_id": "t1"}}
        state = app.invoke({"device": "linux", "reply": "", "draft_id": None,
                            "destination": None, "action_id": None}, config)
        self.assertEqual(state["__interrupt__"][0].value["destination"], "test-desk")
        with self.assertRaisesRegex(Denied, "dispatch before confirmation denied"):
            lab.send("A71")
        self.assertEqual(lab.provider.count(), 0)
        resume(app, config, "confirm")
        self.assertEqual(lab.send("A71"), "D-104")
        self.assertEqual(lab.provider.count(), 1)

    def test_declined_draft_writes_nothing(self):
        lab = Lab()
        app = build_journey(lab)
        config = {"configurable": {"thread_id": "t2"}}
        app.invoke({"device": "linux", "reply": "", "draft_id": None,
                    "destination": None, "action_id": None}, config)
        self.assertIsNone(resume(app, config, "cancel")["action_id"])
        self.assertEqual(lab.provider.count(), 0)


class ToolContractTest(unittest.TestCase):
    def test_binding_fields_and_revision(self):
        require_tool("staging", "staging-worker", "test-desk", 3, FIELDS)
        for args, reason in (
            (("staging", "staging-worker", "internal-desk", 3, FIELDS), "tool binding denied"),
            (("staging", "staging-worker", "test-desk", 3, dict(FIELDS, attachment="x")),
             "tool fields denied"),
            (("staging", "staging-worker", "test-desk", 4, FIELDS), "tool contract revision denied"),
        ):
            with self.assertRaisesRegex(Denied, reason):
                require_tool(*args)

    def test_suspension_is_read_at_send_time(self):
        lab = Lab()
        lab.seed("A71")
        policy.WRITES_ENABLED["value"] = False
        try:
            with self.assertRaisesRegex(Denied, "ticket writes suspended"):
                lab.send("A71")
        finally:
            policy.WRITES_ENABLED["value"] = True
        self.assertEqual(lab.provider.count(), 0)


class ApprovalTest(unittest.TestCase):
    def test_edit_after_confirmation_needs_fresh_approval(self):
        lab = Lab()
        lab.seed("A71")
        edit(lab.db, ALICE, "draft-A71", dict(FIELDS, summary="Different request"))
        with self.assertRaisesRegex(Denied, "fresh approval required"):
            lab.send("A71")
        self.assertEqual(lab.provider.count(), 0)

    def test_reapproved_revision_sends_the_edited_summary(self):
        from desk import storage
        lab = Lab()
        lab.seed("A71")
        edit(lab.db, ALICE, "draft-A71", dict(FIELDS, summary="Different request"))
        storage.confirm(lab.db, ALICE, "draft-A71", "A72", seen_revision=2)
        self.assertEqual(lab.send("A72"), "D-104")
        ticket = lab.provider.ticket("key-A72")
        self.assertEqual(ticket["fields"]["summary"], "Different request")

    def test_replay_returns_the_same_receipt(self):
        lab = Lab()
        lab.seed("A71")
        self.assertEqual(lab.send("A71"), lab.send("A71"))
        self.assertEqual(lab.provider.count(), 1)

    def test_confirming_an_unseen_revision_is_refused(self):
        from desk import storage
        lab = Lab()
        storage.create_draft(lab.db, ALICE, "draft-A71", FIELDS)
        edit(lab.db, ALICE, "draft-A71", dict(FIELDS, summary="Edited by someone"))
        with self.assertRaisesRegex(Denied, "draft changed since you reviewed it"):
            storage.confirm(lab.db, ALICE, "draft-A71", "A71", seen_revision=1)
        self.assertEqual(lab.provider.count(), 0)

    def test_audit_row_carries_the_evidence_chain(self):
        lab = Lab()
        lab.seed("A71")
        lab.send("A71")
        row = lab.audit[-1]
        for field in ("subject", "actor", "action", "revision", "contract_revision",
                      "decision", "correlation_id", "receipt"):
            self.assertIn(field, row)
        self.assertEqual((row["subject"], row["actor"]), ("alice", "desk-agent"))

    def test_double_confirm_is_one_action(self):
        from desk import storage
        lab = Lab()
        lab.seed("A71")
        again = storage.confirm(lab.db, ALICE, "draft-A71", "A99", seen_revision=1)
        self.assertEqual(again, "A71")
        lab.send("A71")
        with self.assertRaisesRegex(Denied, "dispatch before confirmation denied"):
            lab.send("A99")
        self.assertEqual(lab.provider.count(), 1)

    def test_only_the_requester_may_edit(self):
        lab = Lab()
        lab.seed("A71")
        with self.assertRaisesRegex(Denied, "not your draft"):
            edit(lab.db, BOB, "draft-A71", FIELDS)


class EntitlementTest(unittest.TestCase):
    """Confirmation is not enough: the application checks this employee may create it."""

    def test_contractor_cannot_confirm_a_ticket(self):
        from desk import storage
        from desk.access import CAROL
        lab = Lab()
        storage.create_draft(lab.db, CAROL, "draft-C01", FIELDS)
        with self.assertRaisesRegex(Denied, "not permitted to create this ticket"):
            storage.confirm(lab.db, CAROL, "draft-C01", "C01", seen_revision=1)
        self.assertEqual(lab.provider.count(), 0)

    def test_entitlement_removed_before_dispatch(self):
        lab = Lab()
        lab.seed("A71")
        with mock.patch.dict("desk.dispatch.PERMITTED", {"employees": set()}):
            with self.assertRaisesRegex(Denied, "not permitted to create this ticket"):
                lab.send("A71")
        self.assertEqual(lab.provider.count(), 0)

    def test_destination_changed_after_confirmation(self):
        lab = Lab()
        lab.seed("A71")
        with lab.db:
            lab.db.execute("UPDATE drafts SET destination='hardware-desk'")
        with self.assertRaisesRegex(Denied, "fresh approval required"):
            lab.send("A71")
        self.assertEqual(lab.provider.count(), 0)

    def test_edit_landing_mid_send_is_caught(self):
        from desk import worker
        lab = Lab()
        lab.seed("A71")
        real = worker.require_tool

        def edit_then_check(*args):
            edit(lab.db, ALICE, "draft-A71", dict(FIELDS, summary="Changed mid-send"))
            return real(*args)

        with mock.patch("desk.worker.require_tool", edit_then_check):
            with self.assertRaisesRegex(Denied, "fresh approval required"):
                lab.send("A71")
        self.assertEqual(lab.provider.count(), 0)

    def test_no_edit_once_sent(self):
        lab = Lab()
        lab.seed("A71")
        lab.send("A71")
        with self.assertRaisesRegex(Denied, "draft already sent"):
            edit(lab.db, ALICE, "draft-A71", FIELDS)


class IdentityTest(unittest.TestCase):
    def test_delegated_token_is_scoped_to_one_app(self):
        lab = IdentityLab()
        token = lab.delegated(CASE)
        self.assertEqual(lab.apps.call(token, CASE), "C17")
        self.assertEqual(outcome(lab.apps.call, token, INCIDENT), "wrong audience")
        self.assertEqual(lab.apps.call(lab.autonomous(INCIDENT), INCIDENT), "I12")

    def test_token_expires_after_sixty_seconds(self):
        now = {"t": 0}
        lab = IdentityLab(clock=lambda: now["t"])
        token = lab.delegated(CASE)
        now["t"] = TOKEN_LIFETIME
        self.assertEqual(outcome(lab.apps.call, token, CASE), "token expired or unknown")

    def test_audit_names_subject_and_actor_never_the_token(self):
        lab = IdentityLab()
        token = lab.delegated(CASE)
        self.assertEqual(lab.audit[-1]["subject"], "alice")
        self.assertEqual(lab.audit[-1]["actor"], "desk-agent")
        self.assertNotIn(token, str(lab.audit))


class McpTest(unittest.TestCase):
    def test_stdio_server(self):
        self.assertEqual(demo(), ["protocol: 2025-11-25", "tools: ticket.create",
                                  "error: tool fields denied", "D-104", "D-104"])


if __name__ == "__main__":
    unittest.main()
