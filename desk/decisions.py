"""Decision functions that propose the next action (Chapter 2).

Each one takes the projected model context and returns {"action", "guide"}.
- decision: the scripted selector, deterministic, the default.
- classifier_decision: a tiny cosine-similarity text classifier.
A hosted language model plugs in the same way; see desk/models.py.
"""

import math
import re

from desk import trace


def _proposal(action, guide=""):
    return {"action": action, "guide": guide}


def decision(context):
    """Scripted selector: ask, then search once, then cite or hand off."""
    if context["device"] in ("", "unknown"):
        p = _proposal("ask_device")
    elif not context["searched"]:
        p = _proposal("search_guides")
    elif context["evidence"]:
        p = _proposal("cite_guide", context["evidence"][0]["id"])
    else:
        p = _proposal("handoff")
    trace.record(decider="scripted", context_fields=sorted(context), proposal=p)
    return p


# Six labeled examples. Open this list to see which words drive each choice.
EXAMPLES = (
    ("vpn disconnects when laptop wakes from sleep", "connection"),
    ("connection drops after wake", "connection"),
    ("desk connect loses network after sleep", "connection"),
    ("printer jam on floor three", "other"),
    ("request a new monitor", "other"),
    ("reset my badge photo", "other"),
)


def _vector(text):
    words = re.findall(r"[a-z]+", text.lower())
    vec = {}
    for w in words:
        vec[w] = vec.get(w, 0) + 1
    return vec


def _cosine(a, b):
    dot = sum(a[k] * b.get(k, 0) for k in a)
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm if norm else 0.0


def classify(message):
    """Return (label, score) of the closest labeled example."""
    v = _vector(message)
    best = max(EXAMPLES, key=lambda ex: _cosine(v, _vector(ex[0])))
    return best[1], round(_cosine(v, _vector(best[0])), 3)


def classifier_decision(context):
    """Route likely connection problems to guide lookup; hand off the rest."""
    label, score = classify(context["symptom"])
    if label != "connection":
        p = _proposal("handoff")
        trace.record(decider="classifier", label=label, score=score, proposal=p)
        return p
    return decision(context)
