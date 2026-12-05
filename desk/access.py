"""Synthetic identities. The application, not the model, decides who is asking."""

from dataclasses import dataclass


class Denied(Exception):
    """Raised when a subject may not perform an action or read a resource."""


@dataclass(frozen=True)
class Subject:
    name: str
    tenant: str
    groups: frozenset


ALICE = Subject("alice", "acme", frozenset({"employees"}))
BOB = Subject("bob", "acme", frozenset({"employees"}))
ADMIN = Subject("admin", "acme", frozenset({"employees", "administrators"}))

# A contractor is signed in and may confirm a draft, but is not permitted to
# create service desk tickets (Chapter 1's contractor gap).
CAROL = Subject("carol", "acme", frozenset({"contractors"}))

SUBJECTS = {s.name: s for s in (ALICE, BOB, ADMIN, CAROL)}
