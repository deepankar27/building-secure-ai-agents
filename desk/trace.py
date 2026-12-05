"""Decision records (Chapter 2).

Each step of a run appends one record: who proposed what, what the
application decided, and which evidence was involved. Records hold
identifiers and field names, not raw employee text.
"""

import json
import time
import uuid

_records = []
_run = {"id": None, "step": 0}


def start_run():
    _records.clear()
    _run["id"] = "run-" + uuid.uuid4().hex[:8]
    _run["step"] = 0
    return _run["id"]


def record(**fields):
    if _run["id"] is None:
        start_run()
    _run["step"] += 1
    entry = {"run_id": _run["id"], "step": _run["step"],
             "at": round(time.time(), 3)}
    entry.update(fields)
    _records.append(entry)
    return entry


def records():
    return list(_records)


def dumps():
    return "\n".join(json.dumps(r, sort_keys=True) for r in _records)
