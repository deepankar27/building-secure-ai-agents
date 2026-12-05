"""The worker: the only code that writes to the ticket provider (Chapters 5-6).

It is plain Python, outside the LangGraph graph. Graph nodes may write to the
outbox; they never call the provider. Each send:
  1. claims the action atomically (pending -> attempted), so two workers never
     both treat it as fresh;
  2. reloads the draft, re-resolves the destination, and re-checks the tool
     contract and the write switch against current policy;
  3. sends with the idempotency key stored in the outbox row, never a new one.
An action already "attempted" (a lost reply, a crashed worker) is recovered by
receipt first: look the key up at the provider before sending anything.
"""

from desk.access import SUBJECTS, Denied
from desk.dispatch import may_create, resolve
from desk.policy import CONTRACT_REVISION, require_tool
from desk.storage import load

ENV, BINDING, ACTOR = "staging", "staging-worker", "desk-agent"


def _row(db, action_id):
    return db.execute("SELECT draft_id, revision, idem_key, status, receipt FROM outbox "
                      "WHERE action_id=?", (action_id,)).fetchone()


def _filed(db, action_id, receipt):
    with db:
        db.execute("UPDATE outbox SET status='filed', receipt=? WHERE action_id=?",
                   (receipt, action_id))
    return receipt


def _blocked(db, action_id, reason):
    """A send that current policy refuses is recorded, never left looking 'pending'."""
    with db:
        db.execute("UPDATE outbox SET status='blocked', reason=? WHERE action_id=? "
                   "AND status != 'filed'", (reason, action_id))


def send(db, provider, action_id, audit=None):
    row = _row(db, action_id)
    if row is None:
        raise Denied("dispatch before confirmation denied")
    try:
        return _send(db, provider, action_id, row, audit)
    except Denied as error:
        if str(error) != "ticket writes suspended":      # a pause is temporary
            _blocked(db, action_id, str(error))
        raise


def _send(db, provider, action_id, row, audit):
    draft_id, approved_revision, key, status, receipt = row
    if status == "filed":
        return receipt
    if status == "blocked":
        raise Denied(db.execute("SELECT reason FROM outbox WHERE action_id=?",
                                (action_id,)).fetchone()[0])
    if status == "attempted":
        found = provider.lookup(key)              # recovery by receipt
        if found:
            # Trust the key only if the provider holds what was approved.
            draft, ticket = load(db, draft_id), provider.ticket(key)
            if (ticket["destination"], ticket["fields"]) != (draft["destination"],
                                                             draft["fields"]):
                raise Denied("receipt does not match the approved draft")
            if audit is not None:
                audit.append({"subject": draft["subject"], "actor": ACTOR, "action": action_id,
                              "revision": approved_revision,
                              "contract_revision": CONTRACT_REVISION,
                              "decision": "recovered by receipt", "correlation_id": key,
                              "receipt": found})
            return _filed(db, action_id, found)
    draft = load(db, draft_id)
    if not may_create(SUBJECTS[draft["subject"]], draft["fields"]["category"]):
        raise Denied("not permitted to create this ticket")   # entitlement removed
    if resolve(draft["fields"]["category"], ENV) != draft["destination"]:
        raise Denied("fresh approval required")
    require_tool(ENV, BINDING, draft["destination"], CONTRACT_REVISION, draft["fields"])
    # Claim and revision check in one statement: an edit that lands after the
    # check above still makes this claim fail, and once claimed, edits are refused.
    with db:
        claimed = db.execute(
            "UPDATE outbox SET status='attempted' WHERE action_id=? "
            "AND status IN ('pending', 'attempted') "
            "AND revision = (SELECT revision FROM drafts WHERE id=?)",
            (action_id, draft_id)).rowcount
    if not claimed:
        current = _row(db, action_id)
        if current[3] == "filed":                 # another worker won the race
            return current[4]
        raise Denied("fresh approval required")
    draft = load(db, draft_id)                    # the claimed revision's fields
    receipt = provider.create(key, draft["destination"], draft["fields"])
    _filed(db, action_id, receipt)
    if audit is not None:
        audit.append({"subject": draft["subject"], "actor": ACTOR, "action": action_id,
                      "revision": approved_revision, "contract_revision": CONTRACT_REVISION,
                      "decision": "allowed", "correlation_id": key, "receipt": receipt})
    return receipt


def status(db, action_id):
    row = _row(db, action_id)
    return row[3] if row else None


def status_for(db, subject, action_id):
    """What a returning employee may see: only their own action, rechecked now."""
    row = _row(db, action_id)
    if row is None or load(db, row[0])["subject"] != subject.name:
        raise Denied("no such request")            # same answer for missing and not yours
    reason = db.execute("SELECT reason FROM outbox WHERE action_id=?", (action_id,)).fetchone()[0]
    view = {"status": row[3], "receipt": row[4]}
    if reason:
        view["reason"] = reason
    return view


RETIRED = "retired: handed to staffed support"


def retire(db, provider):
    """Chapter 9 retirement, after new work has stopped being admitted.

    Drain: an attempted action is resolved by receipt first. Anything still
    unsent at cutoff is blocked for good (it can never be sent later) and
    returned, so each one becomes a staffed-support ticket with a record.
    """
    handed_off = []
    rows = db.execute("SELECT action_id, idem_key, status FROM outbox "
                      "WHERE status IN ('pending', 'attempted')").fetchall()
    for action_id, key, status in rows:
        receipt = provider.lookup(key) if status == "attempted" else None
        if receipt:
            _filed(db, action_id, receipt)
            continue
        _blocked(db, action_id, RETIRED)
        handed_off.append(action_id)
    return handed_off
