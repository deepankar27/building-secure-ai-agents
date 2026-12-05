"""Chapter 5: drafts, approvals, and the outbox in one SQLite database.

Confirmation binds to one draft revision. Approval and the outbox row are
written in the same transaction, so there is never an approval without a
queued action or a queued action without an approval (Chapter 6 explains the
outbox). The server alone writes the resolved destination into the draft.
"""

import json
import sqlite3

from desk.access import Denied
from desk.dispatch import may_create, resolve

SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts   (id TEXT PRIMARY KEY, subject TEXT, revision INTEGER,
                       fields TEXT, destination TEXT);
CREATE TABLE IF NOT EXISTS approvals(draft_id TEXT, revision INTEGER, action_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS outbox   (action_id TEXT PRIMARY KEY, draft_id TEXT, revision INTEGER,
                       idem_key TEXT, status TEXT, receipt TEXT, reason TEXT);
"""


def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def create_draft(db, subject, draft_id, fields, env="staging"):
    destination = resolve(fields["category"], env)
    with db:
        db.execute("INSERT INTO drafts VALUES (?, ?, 1, ?, ?)",
                   (draft_id, subject.name, json.dumps(fields), destination))
    return destination


def load(db, draft_id):
    row = db.execute("SELECT subject, revision, fields, destination FROM drafts WHERE id=?",
                     (draft_id,)).fetchone()
    if row is None:
        raise Denied("no such draft")
    return {"subject": row[0], "revision": row[1], "fields": json.loads(row[2]),
            "destination": row[3]}


def sending(db, draft_id):
    """True while an approved action for this draft is being sent or has been filed."""
    return db.execute("SELECT 1 FROM outbox WHERE draft_id=? AND status IN "
                      "('attempted', 'filed')", (draft_id,)).fetchone() is not None


def edit(db, subject, draft_id, fields):
    """Any change to a draft makes a new revision; earlier approval no longer covers it."""
    draft = load(db, draft_id)
    if draft["subject"] != subject.name:
        raise Denied("not your draft")
    # Check and update in one statement, so an edit can never slip in after a
    # worker has claimed the draft (the claim re-checks the revision the same way).
    with db:
        changed = db.execute(
            "UPDATE drafts SET fields=?, revision=revision+1 WHERE id=? AND NOT EXISTS "
            "(SELECT 1 FROM outbox WHERE draft_id=? AND status IN ('attempted', 'filed'))",
            (json.dumps(fields), draft_id, draft_id)).rowcount
    if not changed:
        raise Denied("draft already sent; start a new request")


def confirm(db, subject, draft_id, action_id, seen_revision):
    """The employee confirms the revision they saw: approval + outbox row, one transaction."""
    draft = load(db, draft_id)
    if draft["subject"] != subject.name:
        raise Denied("not your draft")
    if draft["revision"] != seen_revision:
        raise Denied("draft changed since you reviewed it")
    if not may_create(subject, draft["fields"]["category"]):
        raise Denied("not permitted to create this ticket")
    existing = db.execute("SELECT action_id FROM approvals WHERE draft_id=? AND revision=?",
                          (draft_id, draft["revision"])).fetchone()
    if existing:                       # confirming the same revision twice is one action
        return existing[0]
    with db:
        db.execute("INSERT INTO approvals VALUES (?, ?, ?)",
                   (draft_id, draft["revision"], action_id))
        db.execute("INSERT INTO outbox VALUES (?, ?, ?, ?, 'pending', NULL, NULL)",
                   (action_id, draft_id, draft["revision"], f"key-{action_id}"))
    return action_id
