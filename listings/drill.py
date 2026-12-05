"""Chapter 9 drill: plant the duplicate-ticket defect in staging, then retest.

The defect: after a lost reply, the worker generates a new key at send time
instead of reusing the one stored in the outbox. Run with --fixed for the
retest that must pass (lost reply, worker restart, one ticket).
"""

import sys
from unittest import mock

from desk import worker
from desk.scenario import sandbox

REAL_ROW = worker._row


def new_key_at_send(db, action_id):
    row = REAL_ROW(db, action_id)
    if row and row[3] == "attempted":
        row = (row[0], row[1], row[2] + "-regenerated", row[3], row[4])
    return row


if __name__ == "__main__":
    fixed = "--fixed" in sys.argv
    with sandbox() as lab:
        lab.seed("A71")
        try:
            lab.send("A71", lose_reply=True)
        except TimeoutError:
            print("pending: receipt unknown")
        lab.restart()
        if fixed:
            lab.send("A71")
        else:
            with mock.patch("desk.worker._row", new_key_at_send):
                lab.send("A71")
        receipts = [r[0] for r in lab.provider.db.execute(
            "SELECT receipt FROM tickets ORDER BY receipt")]
        print("receipts:", ", ".join(receipts))
        print("tickets:", lab.provider.count())
