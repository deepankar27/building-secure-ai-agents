"""Validate a proposed action and carry it out (Chapter 2).

The model proposes; this module decides. A proposal that is malformed, names
an unknown action, or cites a guide that is not in this run's evidence does
nothing: the employee gets the staffed-support handoff, and the decision record
keeps the reason (Chapter 1, Q-03).
"""

from desk import trace
from desk.guides import BY_ID, eligible

ACTIONS = ("ask_device", "search_guides", "cite_guide", "handoff")
FIELDS = ("action", "guide")

ASK_DEVICE = "Which device are you using: Mac, Windows, or Linux?"
HANDOFF = ("I couldn't find a current guide for that device. "
           "I can prepare a ticket for the service desk.")


def validate(proposal):
    """Return None if the proposal is acceptable, else the reason it is not."""
    if not isinstance(proposal, dict):
        return "proposal is not an object"
    if set(proposal) != set(FIELDS):
        return "fields must be exactly: " + ", ".join(FIELDS)
    action, guide = proposal["action"], proposal["guide"]
    if action not in ACTIONS:
        return f"unknown action {action!r}"
    if not isinstance(guide, str):
        return "guide must be a string"
    if action != "cite_guide" and guide != "":
        return "guide must be empty unless action is cite_guide"
    return None


def apply(proposal, state, subject):
    """Apply one proposal. Return the visible result, or None to continue."""
    problem = validate(proposal)
    if problem:
        trace.record(proposal=proposal, verdict="rejected", reason=problem,
                     result="handoff")
        return HANDOFF

    action = proposal["action"]

    if action == "ask_device":
        trace.record(proposal=proposal, verdict="accepted", result="ask_device")
        return ASK_DEVICE

    if action == "search_guides":
        if state["device"] in ("", "unknown"):
            trace.record(proposal=proposal, verdict="rejected",
                         reason="device unknown", result="ask_device")
            return ASK_DEVICE
        if state["searched"]:
            trace.record(proposal=proposal, verdict="rejected",
                         reason="search already used this turn", result="handoff")
            return HANDOFF
        state["evidence"] = eligible(subject, state["device"])
        state["searched"] = True
        trace.record(proposal=proposal, verdict="accepted", result="searched",
                     subject=subject.name, device=state["device"],
                     filter={"lifecycle": "current",
                             "groups": sorted(subject.groups)},
                     evidence=[f"{g.id}@{g.revision}" for g in state["evidence"]])
        if not state["evidence"]:
            trace.record(reason="no eligible guide", result="handoff")
            return HANDOFF
        return None

    if action == "cite_guide":
        ids = {g.id for g in state["evidence"]}
        if proposal["guide"] not in ids:
            trace.record(proposal=proposal, verdict="rejected",
                         reason="guide not in this run's evidence", result="handoff")
            return HANDOFF
        # Recheck at cite time (Chapter 3): the guide must still be eligible
        # for this employee at the revision this run retrieved.
        cited = next(g for g in state["evidence"] if g.id == proposal["guide"])
        still = {g.id: g.revision for g in eligible(subject, state["device"])}
        if still.get(cited.id) != cited.revision:
            trace.record(proposal=proposal, verdict="rejected",
                         reason="guide no longer current", result="handoff",
                         evidence=[f"{cited.id}@{cited.revision}"])
            return HANDOFF
        guide = BY_ID[proposal["guide"]]
        trace.record(proposal=proposal, verdict="accepted", result="cited",
                     evidence=[f"{guide.id}@{guide.revision}"])
        return f"{guide.text} [{guide.id}]"

    trace.record(proposal=proposal, verdict="accepted", result="handoff")
    return HANDOFF
