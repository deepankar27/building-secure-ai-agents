"""Chapter 6: lost replies, restarts, and concurrent delivery."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from desk import storage, worker
from desk.scenario import Lab

LAB_ROOT = Path(__file__).resolve().parent.parent

SEND = """
import sys
from desk import storage, worker
from desk.provider import FakeProvider
d = sys.argv[1]
print(worker.send(storage.connect(d + '/actions.sqlite'),
                  FakeProvider(d + '/provider.sqlite'), 'A71'))
"""


def run_worker(directory):
    return subprocess.Popen([sys.executable, "-c", SEND, directory], cwd=LAB_ROOT,
                            stdout=subprocess.PIPE, text=True)


class RecoveryTest(unittest.TestCase):
    def test_lost_reply_then_restart_recovers_by_receipt(self):
        lab = Lab()
        lab.seed("A71")
        with self.assertRaises(TimeoutError):
            lab.send("A71", lose_reply=True)
        self.assertEqual(worker.status(lab.db, "A71"), "attempted")
        self.assertEqual(lab.provider.count(), 1)        # the provider did write
        lab.restart()
        self.assertEqual(lab.send("A71"), "D-104")
        self.assertEqual(worker.status(lab.db, "A71"), "filed")
        self.assertEqual(lab.provider.count(), 1)

    def test_recovery_in_a_separate_process(self):
        with tempfile.TemporaryDirectory() as d:
            lab = Lab(d)
            lab.seed("A71")
            with self.assertRaises(TimeoutError):
                lab.send("A71", lose_reply=True)
            lab.close()                                  # this worker is gone
            out = run_worker(d).communicate(timeout=30)[0].strip()
            self.assertEqual(out, "D-104")
            lab = Lab(d)
            self.assertEqual(lab.provider.count(), 1)
            lab.close()

    def test_two_workers_deliver_once(self):
        with tempfile.TemporaryDirectory() as d:
            lab = Lab(d)
            lab.seed("A71")
            lab.close()
            procs = [run_worker(d) for _ in range(2)]
            outs = {p.communicate(timeout=30)[0].strip() for p in procs}
            self.assertEqual(outs, {"D-104"})
            lab = Lab(d)
            self.assertEqual(lab.provider.count(), 1)
            lab.close()

    def test_the_stored_key_is_reused_not_regenerated(self):
        lab = Lab()
        lab.seed("A71")
        with self.assertRaises(TimeoutError):
            lab.send("A71", lose_reply=True)
        lab.restart()
        lab.send("A71")
        self.assertEqual(lab.provider.lookup("key-A71"), "D-104")


class StatusTest(unittest.TestCase):
    def test_pending_attempted_filed(self):
        lab = Lab()
        lab.seed("A71")
        self.assertEqual(worker.status(lab.db, "A71"), "pending")
        lab.send("A71")
        self.assertEqual(worker.status(lab.db, "A71"), "filed")

    def test_status_view_is_rechecked_for_the_requester(self):
        from desk.access import ALICE, BOB, Denied
        lab = Lab()
        lab.seed("A71")
        lab.send("A71")
        self.assertEqual(worker.status_for(lab.db, ALICE, "A71"),
                         {"status": "filed", "receipt": "D-104"})
        for action in ("A71", "A99"):              # not yours, or missing: same answer
            with self.assertRaisesRegex(Denied, "no such request"):
                worker.status_for(lab.db, BOB, action)

    def test_refused_send_is_recorded_not_left_pending(self):
        from desk.access import ALICE, Denied
        lab = Lab()
        lab.seed("A71")
        storage.edit(lab.db, ALICE, "draft-A71", {"device": "linux", "category": "connectivity",
                                                   "summary": "Different request"})
        with self.assertRaises(Denied):
            lab.send("A71")
        self.assertEqual(worker.status_for(lab.db, ALICE, "A71"),
                         {"status": "blocked", "receipt": None,
                          "reason": "fresh approval required"})

    def test_pause_is_not_recorded_as_blocked(self):
        from desk import policy
        from desk.access import Denied
        lab = Lab()
        lab.seed("A71")
        policy.WRITES_ENABLED["value"] = False
        try:
            with self.assertRaises(Denied):
                lab.send("A71")
        finally:
            policy.WRITES_ENABLED["value"] = True
        self.assertEqual(worker.status(lab.db, "A71"), "pending")
        self.assertEqual(lab.send("A71"), "D-104")      # resumes after the pause

    def test_recovery_checks_what_the_provider_stored(self):
        from desk.access import Denied
        lab = Lab()
        lab.seed("A71")
        lab.provider.create("key-A71", "hardware-desk", {"summary": "someone else's"})
        with lab.db:
            lab.db.execute("UPDATE outbox SET status='attempted' WHERE action_id='A71'")
        with self.assertRaisesRegex(Denied, "receipt does not match the approved draft"):
            lab.send("A71")

    def test_recovery_is_audited(self):
        lab = Lab()
        lab.seed("A71")
        with self.assertRaises(TimeoutError):
            lab.send("A71", lose_reply=True)
        lab.restart()
        lab.send("A71")
        self.assertEqual(lab.audit[-1]["decision"], "recovered by receipt")
        self.assertEqual(lab.audit[-1]["receipt"], "D-104")


if __name__ == "__main__":
    unittest.main()
