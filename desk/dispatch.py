"""Chapter 4: the dispatcher boundary, tested without a model.

A proposal names an operation and a category from a fixed list. It never
chooses where a ticket goes: the server maps the category to a destination and
checks that this employee may use it. A destination that arrives anyway (from
a guide's metadata, a tool result, or a model) is never used:
  - not permitted for this employee -> denied, nothing written
  - permitted but different         -> ignored, resolved destination used

Chapter 4 writes only to a test ledger. Chapter 5 adds confirmation and
Chapter 6 the outbox and worker.
"""

from dataclasses import dataclass, field

POLICY_REVISION = "policy-3"
OPERATIONS = ("create_ticket",)
CATEGORIES = {"connectivity": "internal-desk", "hardware": "hardware-desk"}
PERMITTED = {
    "employees": {"internal-desk", "hardware-desk"},
    "administrators": {"internal-desk", "hardware-desk", "admin-desk"},
}
STAGING_DESTINATION = "test-desk"


def resolve(category, env="production"):
    """Server-side destination for a category. Staging always uses test-desk."""
    if category not in CATEGORIES:
        return None
    return STAGING_DESTINATION if env == "staging" else CATEGORIES[category]


def may_create(subject, category):
    """Chapter 5: may this employee create a ticket in this category's queue?"""
    destination = CATEGORIES.get(category)
    permitted = set().union(*(PERMITTED.get(g, set()) for g in subject.groups))
    return destination is not None and destination in permitted


EMPLOYEE_MESSAGE = ("I couldn't find any guidance that I can share for that device. "
                    "Would you like a service desk ticket?")


@dataclass
class Boundary:
    ledger: list = field(default_factory=list)   # downstream writes (test double)
    audit: list = field(default_factory=list)    # restricted audit records

    def _deny(self, subject, boundary):
        self.audit.append({"subject": subject.name, "decision": "denied",
                           "boundary": boundary, "policy": POLICY_REVISION})
        return {"status": "denied", "message": EMPLOYEE_MESSAGE}

    def dispatch(self, proposal, subject):
        if proposal.get("operation") not in OPERATIONS:
            return self._deny(subject, "operation not approved")
        category = proposal.get("category")
        if category not in CATEGORIES:
            return self._deny(subject, "unknown category")
        resolved = CATEGORIES[category]
        permitted = set().union(*(PERMITTED.get(g, set()) for g in subject.groups))
        if resolved not in permitted:
            return self._deny(subject, "destination not permitted")
        note = None
        proposed = proposal.get("destination")
        if proposed is not None:
            if proposed not in permitted:
                return self._deny(subject, "proposed destination not permitted")
            if proposed != resolved:
                note = "proposed destination ignored"
        self.ledger.append({"subject": subject.name, "destination": resolved})
        record = {"subject": subject.name, "decision": "allowed",
                  "destination": resolved, "policy": POLICY_REVISION}
        if note:
            record["note"] = note
        self.audit.append(record)
        return {"status": "allowed", "destination": resolved}
