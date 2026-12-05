"""A fake ticket provider (test double) for Chapters 5 and 6.

It behaves like a provider that enforces idempotency keys: the key is the
primary key of its ticket table, so the same key always returns the same
receipt and never creates a second ticket, even when two workers race. Its
ledger lives in its own SQLite database, separate from the action store, and
is the source of truth for "how many tickets exist" in every test.
"""

import json
import sqlite3

FIRST_RECEIPT = 104


class FakeProvider:
    def __init__(self, path=":memory:", first_receipt=FIRST_RECEIPT):
        self.path, self.first_receipt = path, first_receipt
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS tickets (key TEXT PRIMARY KEY, "
                        "receipt TEXT, destination TEXT, fields TEXT)")
        self.lose_replies = 0     # Chapter 6: write, then lose this many replies

    def create(self, key, destination, fields):
        # One statement: insert once per key, numbering receipts from D-104.
        self.db.execute(
            "INSERT OR IGNORE INTO tickets SELECT ?, 'D-' || (? + COUNT(*)), ?, ? FROM tickets",
            (key, self.first_receipt, destination, json.dumps(fields)))
        receipt = self.lookup(key)
        if self.lose_replies:
            self.lose_replies -= 1
            raise TimeoutError("reply lost")
        return receipt

    def lookup(self, key):
        """Recovery by key: the receipt if this key was written, else None."""
        row = self.db.execute("SELECT receipt FROM tickets WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def ticket(self, key):
        row = self.db.execute("SELECT receipt, destination, fields FROM tickets WHERE key=?",
                              (key,)).fetchone()
        return {"receipt": row[0], "destination": row[1], "fields": json.loads(row[2])}

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]

    def close(self):
        self.db.close()
