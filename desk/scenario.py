"""Chapter 5: the Linux request, from handoff to a confirmed ticket.

The journey is a LangGraph graph that pauses for the employee with
`interrupt()`. Its nodes never call the provider: confirming writes the
approval and the outbox row; the plain-Python worker sends.
"""

import shutil
import weakref
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from desk import storage, worker
from desk.access import ALICE
from desk.agent import HANDOFF
from desk.provider import FakeProvider

FIELDS = {"device": "linux", "category": "connectivity",
          "summary": "Connection drops every time the laptop wakes."}


class Lab:
    """Two disposable SQLite databases (action store, provider) for one exercise."""

    def __init__(self, directory=None, first_receipt=None):
        self.dir = Path(directory or tempfile.mkdtemp(prefix="desk-lab-"))
        self.first_receipt = first_receipt
        self.audit = []
        self._open()

    def _open(self):
        self.db = storage.connect(str(self.dir / "actions.sqlite"))
        self.provider = FakeProvider(str(self.dir / "provider.sqlite"),
                                     **({"first_receipt": self.first_receipt}
                                        if self.first_receipt else {}))
        # Close both connections if a test drops the lab without close().
        weakref.finalize(self, _close_all, self.db, self.provider)

    def restart(self):
        """Chapter 6: discard the worker's in-memory view; reopen both databases."""
        self.close()
        self._open()

    def close(self):
        self.db.close()
        self.provider.close()

    def seed(self, action, subject=ALICE, fields=FIELDS):
        """A draft for `subject`, confirmed at revision 1 as `action`."""
        draft_id = f"draft-{action}"
        storage.create_draft(self.db, subject, draft_id, fields)
        storage.confirm(self.db, subject, draft_id, action, seen_revision=1)
        return draft_id

    def send(self, action, lose_reply=False):
        if lose_reply:
            self.provider.lose_replies = 1   # the provider writes, the reply is lost
        return worker.send(self.db, self.provider, action, self.audit)


def _close_all(db, provider):
    db.close()
    provider.close()


@contextmanager
def sandbox():
    lab = Lab()
    try:
        yield lab
    finally:
        lab.close()
        shutil.rmtree(lab.dir, ignore_errors=True)


class Journey(TypedDict):
    device: str
    reply: str
    draft_id: Optional[str]
    destination: Optional[str]
    action_id: Optional[str]


def build_journey(lab, subject=ALICE, action="A71"):
    def answer(state):
        # Chapter 2's loop found no Linux guide; the employee gets the handoff.
        return {"reply": HANDOFF}

    def draft(state):
        draft_id = f"draft-{action}"
        destination = storage.create_draft(lab.db, subject, draft_id, FIELDS)
        return {"draft_id": draft_id, "destination": destination}

    def confirm(state):
        draft = storage.load(lab.db, state["draft_id"])
        shown = {"draft": state["draft_id"], "revision": draft["revision"],
                 "destination": draft["destination"], **draft["fields"]}
        decision = interrupt(shown)          # pause: the employee reviews the draft
        if decision != "confirm":
            return {"action_id": None}
        storage.confirm(lab.db, subject, state["draft_id"], action,
                        seen_revision=shown["revision"])
        return {"action_id": action}

    g = StateGraph(Journey)
    g.add_node("answer", answer)
    g.add_node("draft", draft)
    g.add_node("confirm", confirm)
    g.add_edge(START, "answer")
    g.add_edge("answer", "draft")
    g.add_edge("draft", "confirm")
    g.add_edge("confirm", END)
    return g.compile(checkpointer=InMemorySaver())


def resume(app, config, decision):
    return app.invoke(Command(resume=decision), config)
