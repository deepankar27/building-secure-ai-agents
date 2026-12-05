"""Chapter 5: the reviewed tool contract, enforced by the host.

The platform owner registered one tool, `ticket.create`, at contract revision
3, with a fixed field list, and bound each environment's workload to one
destination. Anything else is a separate decision, so it is denied here.
"""

from desk.access import Denied

TOOL = "ticket.create"
CONTRACT_REVISION = 3
CONTRACT_FIELDS = frozenset({"device", "category", "summary"})
BINDINGS = {("staging", "staging-worker"): "test-desk"}
WRITES_ENABLED = {"value": True}   # operator switch (Rotate access and withdraw a capability)


def require_tool(env, binding, destination, revision, fields):
    """Raise Denied unless this call matches the reviewed registration."""
    if not WRITES_ENABLED["value"]:
        raise Denied("ticket writes suspended")
    if BINDINGS.get((env, binding)) != destination:
        raise Denied("tool binding denied")
    if revision != CONTRACT_REVISION:
        raise Denied("tool contract revision denied")
    if set(fields) != CONTRACT_FIELDS:
        raise Denied("tool fields denied")
