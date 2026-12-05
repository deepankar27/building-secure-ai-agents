"""Chapter 9: release exactly what was tested; pause writes without losing receipts."""

import hashlib
import json
import unittest

from desk import policy
from desk.release import EXPECTED, check, load, paused_lookup, run


def digest():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in EXPECTED.glob("*.json")}


class ReleaseTest(unittest.TestCase):
    def test_matching_binding_is_approved(self):
        lines, code = run()
        self.assertEqual(lines, ["scorecard: PASS",
                                 "manifest r13 production: internal-desk, ticket.create revision 3: approved",
                                 "writes paused; receipt lookup A71: D-104"])
        self.assertEqual(code, 0)

    def test_mismatches_exit_1(self):
        self.assertEqual(run(destination="test-desk"),
                         (["scorecard: PASS", "test-desk: environment or contract mismatch"], 1))
        self.assertEqual(run(contract=4),
                         (["scorecard: PASS",
                           "ticket.create revision 4: environment or contract mismatch"], 1))

    def test_a_holding_scorecard_refuses_the_release(self):
        from unittest import mock
        held = (["candidate: x", "release decision: HOLD"], 1)
        with mock.patch("desk.release.scorecard", lambda: held):
            self.assertEqual(run(), (["scorecard: HOLD", "release refused: the scorecard holds"], 1))

    def test_staging_binding_never_matches_production(self):
        manifest = load("production-manifest.json")
        staging = dict(load("production-binding.json"), environment="staging")
        self.assertEqual(check(manifest, staging)[1], 1)

    def test_fixture_files_are_not_modified(self):
        before = digest()
        run(destination="test-desk")
        run(contract=4)
        run()
        self.assertEqual(digest(), before)

    def test_records_hold_no_secrets(self):
        records = [load("production-manifest.json"), load("production-binding.json")]
        text = json.dumps([{k: v for k, v in r.items() if k != "_note"} for r in records]).lower()
        for word in ("key", "secret", "token", "password", "pk-lf", "sk-lf"):
            self.assertNotIn(word, text)

    def test_drill_shows_the_defect_and_the_fix(self):
        import subprocess, sys
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        out = lambda *a: subprocess.run([sys.executable, "-m", "listings.drill", *a], cwd=root,
                                        capture_output=True, text=True).stdout.splitlines()
        self.assertEqual(out()[-2:], ["receipts: D-104, D-105", "tickets: 2"])
        self.assertEqual(out("--fixed")[-2:], ["receipts: D-104", "tickets: 1"])

    def test_pause_restores_the_previous_switch_not_true(self):
        marker = "operator-set"                  # truthy, but not the literal True
        policy.WRITES_ENABLED["value"] = marker
        try:
            paused_lookup()
            self.assertIs(policy.WRITES_ENABLED["value"], marker)
        finally:
            policy.WRITES_ENABLED["value"] = True

    def test_retirement_drains_then_hands_off_and_never_sends_later(self):
        from desk import worker
        from desk.access import Denied
        from desk.scenario import Lab
        lab = Lab()
        lab.seed("A71")
        try:
            lab.send("A71", lose_reply=True)         # attempted, provider did write
        except TimeoutError:
            pass
        lab.seed("A72")                              # confirmed, never sent
        self.assertEqual(worker.retire(lab.db, lab.provider), ["A72"])
        self.assertEqual(worker.status(lab.db, "A71"), "filed")
        with self.assertRaisesRegex(Denied, "retired: handed to staffed support"):
            lab.send("A72")
        self.assertEqual(lab.provider.count(), 1)

    def test_pause_blocks_sends_but_not_lookups(self):
        receipt, blocked = paused_lookup()
        self.assertEqual(receipt, "D-104")
        self.assertTrue(blocked)
        self.assertTrue(policy.WRITES_ENABLED["value"])      # switch restored


if __name__ == "__main__":
    unittest.main()
