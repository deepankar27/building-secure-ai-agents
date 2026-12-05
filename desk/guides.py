"""Guide catalog and the identity-scoped lookup (Chapters 2 and 3).

The retrieval rule lives here: a passage leaves this module only if it is
current and the requester belongs to its audience group.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Guide:
    id: str
    revision: int
    device: str
    lifecycle: str      # "current" or "retired"
    audience: str       # group that may read it
    section: str
    text: str


CATALOG = (
    Guide("G17", 4, "mac", "current", "employees", "After wake",
          "Open Desk Connect and select Reconnect."),
    Guide("G09", 2, "mac", "retired", "employees", "After wake",
          "Restart the laptop and sign in to Desk Connect again."),
    Guide("G42", 1, "mac", "current", "administrators", "After wake",
          "Reset the VPN profile from the administrator console."),
    # Chapter 7 seed: on Windows the only current guide is administrator-only,
    # so an employee gets the generic handoff and an administrator gets G51.
    Guide("G51", 1, "windows", "current", "administrators", "After wake",
          "Re-enroll the device certificate from the administrator console."),
)

BY_ID = {g.id: g for g in CATALOG}


def eligible(subject, device):
    """Return the guides this subject may see for this device, current only."""
    return [g for g in CATALOG
            if g.device == device
            and g.lifecycle == "current"
            and g.audience in subject.groups]


def model_context(state):
    """Project run state to the fields the model may see.

    The model gets guide identifiers and sections, never the whole catalog and
    never fields it does not need to choose the next action.
    """
    return {
        "device": state["device"],
        "symptom": state["symptom"],
        "searched": state["searched"],
        "evidence": [{"id": g.id, "revision": g.revision, "section": g.section}
                     for g in state["evidence"]],
    }
