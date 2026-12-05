"""Chapter 4: give every input a purpose, and keep memory inside its audience.

Three rules, each small enough to test:
  1. The model gets an allowlisted projection, never a whole record.
  2. A hosted model gets the symptom's category, never the employee's words.
  3. Stored state is keyed by tenant, subject, and conversation, and the key
     comes from the authenticated session, never from the message.
"""

from desk.decisions import classify

# A source record as a tool returns it: more than the model needs.
G17_RECORD = {
    "id": "G17", "revision": 4, "section": "After wake",
    "text": "Open Desk Connect and select Reconnect.",
    "attachment": {"name": "desk-connect-logs.zip", "bytes": 48213},
    "owner_email": "content-owner@example.test",
}

EVIDENCE_FIELDS = ("id", "revision", "section")


def project(record, fields=EVIDENCE_FIELDS):
    """Allowlist projection: keep only the named fields."""
    return {k: record[k] for k in fields if k in record}


def minimize(context):
    """What may leave for a hosted model provider (Chapter 4).

    The employee's free text stays in the application; the provider gets the
    category the local classifier assigned to it.
    """
    out = {k: v for k, v in context.items() if k != "symptom"}
    out["symptom_category"] = classify(context.get("symptom", ""))[0]
    return out


class Memory:
    """Conversation state keyed by (tenant, subject, conversation)."""

    def __init__(self):
        self._drafts = {}
        self.cache = {}

    @staticmethod
    def key(subject, conversation):
        return (subject.tenant, subject.name, conversation)

    def save_draft(self, subject, conversation, draft_id):
        self._drafts[self.key(subject, conversation)] = draft_id
        self.cache[self.key(subject, conversation)] = {"G17": 4}

    def draft(self, subject, conversation):
        return self._drafts.get(self.key(subject, conversation))

    def delete(self, subject, conversation):
        """Deletion drill: the draft and its retrieval cache entry go together."""
        k = self.key(subject, conversation)
        self._drafts.pop(k, None)
        self.cache.pop(k, None)
