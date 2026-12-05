"""Optional Langfuse tracing (Chapter 8).

Tracing turns on only when both keys are set:
    LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY
    LANGFUSE_BASE_URL   (optional: your self-hosted Langfuse; default is Langfuse Cloud)

Without them the lab runs fully offline. The local decision records in
desk/trace.py are always written either way.

Personal data (Chapter 4) and the Chapter 8 telemetry rule: export is allowlist-only. The
mask hook keeps the fields named in ALLOWED and drops every other field,
including employee free text, rejection reasons, and exception messages. A
bare string outside an allowed field is replaced, never exported.
"""

import os
import re

ALLOWED = {
    "action", "guide", "device", "searched", "steps", "proposal", "result",
    "evidence", "id", "revision", "section", "verdict",
    "provider", "model", "stop", "latency_ms",
}
REDACTED = "[redacted]"


def _with_telemetry_fields():
    # The Langfuse allowlist contains the Chapter 8 field table plus the graph fields.
    from desk.telemetry import FIELDS
    return ALLOWED | set(FIELDS)


ALLOWED = _with_telemetry_fields()
_client = None


def enabled():
    return bool(os.environ.get("LANGFUSE_PUBLIC_KEY")
                and os.environ.get("LANGFUSE_SECRET_KEY"))


SAFE_VALUE = re.compile(r"^[A-Za-z0-9_.:@\-]{1,64}$")   # identifiers, not sentences


def _keep(value):
    if isinstance(value, dict):
        return {k: _keep(v) for k, v in value.items() if k in ALLOWED}
    if isinstance(value, (list, tuple)):
        return [_keep(v) for v in value]
    if isinstance(value, str) and not SAFE_VALUE.match(value):
        return REDACTED              # an allowed key never carries free text out
    return value


def redact(*, data, **_kwargs):
    """Langfuse mask hook: keep allowlisted fields only."""
    if isinstance(data, (dict, list, tuple)):
        return _keep(data)
    if data is None or isinstance(data, (bool, int, float)):
        return data
    return REDACTED


def langfuse_callbacks():
    """Return LangGraph callbacks for Langfuse, or [] when tracing is off."""
    global _client
    if not enabled():
        return []
    from langfuse import Langfuse
    from langfuse.langchain import CallbackHandler

    if _client is None:
        _client = Langfuse(mask=redact)
    return [CallbackHandler()]


def flush():
    if _client is not None:
        _client.flush()
