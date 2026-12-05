"""Command-line entry point for the companion lab.

    python3 desk_lab.py --self-test
    python3 desk_lab.py --device mac
    python3 desk_lab.py --message "vpn drops after wake"
    python3 desk_lab.py --device mac --provider anthropic --trace
    python3 desk_lab.py access
"""

import argparse
import sys
import unittest
from pathlib import Path

from desk import trace
from desk.access import ADMIN, ALICE
from desk.decisions import classifier_decision, decision
from desk.guides import eligible
from desk.loop import run

LATER = {}


def self_test():
    here = Path(__file__).resolve().parent
    suite = unittest.defaultTestLoader.discover(str(here / "tests"), top_level_dir=str(here))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


def access():
    for subject in (ALICE, ADMIN):
        ids = ", ".join(g.id for g in eligible(subject, "mac")) or "None"
        print(f"{subject.name}: {ids}")
    return 0


def privacy():
    """Chapter 4: what the model gets, and whose state a lookup returns."""
    from desk.access import BOB
    from desk.guides import model_context
    from desk.privacy import G17_RECORD, Memory, minimize, project

    print("model gets:", ", ".join(project(G17_RECORD)))
    print("dropped:", ", ".join(k for k in G17_RECORD if k not in project(G17_RECORD)))
    sent = minimize(model_context(dict(device="mac", symptom="vpn drops after wake",
                                       searched=False, evidence=[])))
    print("hosted model gets:", ", ".join(sorted(sent)))
    memory = Memory()
    memory.save_draft(ALICE, "desk", "draft-A71")
    for subject in (ALICE, BOB):
        print(f"{subject.name}: {memory.draft(subject, 'desk')}")
    return 0


def journey():
    """Chapter 5: Linux request -> handoff -> reviewed draft -> confirmed ticket."""
    from desk.access import Denied
    from desk.scenario import Lab, build_journey, resume

    lab = Lab()
    app = build_journey(lab)
    config = {"configurable": {"thread_id": "alice-desk"}}
    state = app.invoke({"device": "linux", "reply": "", "draft_id": None,
                        "destination": None, "action_id": None}, config)
    print("agent:", state["reply"])
    shown = state["__interrupt__"][0].value
    print(f"draft for review: {shown['draft']} -> {shown['destination']}")
    try:
        lab.send("A71")
    except Denied as error:
        print(error)
    state = resume(app, config, "confirm")
    print("confirmed:", state["action_id"])
    print("receipt:", lab.send("A71"))
    print("tickets:", lab.provider.count())
    return 0


def mcp():
    """Chapter 5: local MCP client and server over stdio."""
    from desk.mcp_client import demo
    print("\n".join(demo()))
    return 0


def identity():
    """Chapter 5: delegated vs autonomous access, then the audit trail."""
    from desk.business_apps import CASE, INCIDENT
    from desk.identity_demo import IdentityLab, outcome
    from desk.scenario import Lab

    lab = IdentityLab()
    case_token = lab.delegated(CASE)
    print("delegated C17:", outcome(lab.apps.call, case_token, CASE))
    print("same token on I12:", outcome(lab.apps.call, case_token, INCIDENT))
    print("job I12:", outcome(lab.apps.call, lab.autonomous(INCIDENT), INCIDENT))
    desk = Lab()
    desk.seed("A71")
    desk.send("A71")
    rows = lab.audit + [{"journal": "J4", **desk.audit[-1]}]
    for row in rows:
        print("audit:", " ".join(f"{k}={v}" for k, v in row.items()))
    return 0


def evaluate(blocked):
    """Chapter 7: scorecard and release gate. Exit 1 on HOLD so a release job stops."""
    from desk.evals import scorecard
    lines, code = scorecard(blocked)
    print("\n".join(lines))
    return code


def alerts(export_dir=None):
    """Chapter 8: fixed-clock alert fixture; optional deterministic export."""
    from desk.telemetry import alert_lines, fixture
    if export_dir:
        telemetry, _ = fixture()
        out = telemetry.export(export_dir)
        print(f"wrote {out / 'events.jsonl'} and {out / 'traces.json'}")
        return 0
    print("\n".join(alert_lines()))
    return 0


def release(destination=None, contract=None):
    """Chapter 9: compare the approved manifest with this environment's bindings."""
    from desk.release import run as check_release
    lines, code = check_release(destination, contract)
    print("\n".join(lines))
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(prog="desk_lab.py")
    parser.add_argument("exercise", nargs="?", help="access | privacy | journey | mcp | identity | eval | alerts | release")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--device", default="mac")
    parser.add_argument("--message", help="employee message; routes through the classifier")
    parser.add_argument("--provider", help="anthropic | openai: use a hosted model to decide")
    parser.add_argument("--model", help="exact model ID (overrides DESK_MODEL)")
    parser.add_argument("--trace", action="store_true", help="print the decision records")
    parser.add_argument("--destination", help="release: the destination this environment would use")
    parser.add_argument("--contract", type=int, help="release: the tool contract revision it would use")
    parser.add_argument("--export", metavar="DIR", help="alerts: write events.jsonl and traces.json")
    parser.add_argument("--blocked", action="store_true",
                        help="eval: score the archived candidate in expected/blocked-release.json")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.exercise == "access":
        return access()
    if args.exercise == "privacy":
        return privacy()
    if args.exercise == "release":
        return release(args.destination, args.contract)
    if args.exercise == "alerts":
        return alerts(args.export)
    if args.exercise == "eval":
        return evaluate(args.blocked)
    if args.exercise in ("journey", "mcp", "identity"):
        return {"journey": journey, "mcp": mcp, "identity": identity}[args.exercise]()
    if args.exercise in LATER:
        print(f"'{args.exercise}' arrives with {LATER[args.exercise]}; not in this lab version yet.")
        return 2
    if args.exercise:
        parser.error(f"unknown exercise {args.exercise!r}")

    if args.provider:
        from desk.models import hosted_decision
        choose = hosted_decision(args.provider, args.model)
    elif args.message:
        choose = classifier_decision
    else:
        choose = decision

    trace.start_run()
    kwargs = {"choose": choose}
    if args.message:
        kwargs["symptom"] = args.message
    try:
        print(run(args.device, **kwargs))
    except ModuleNotFoundError as err:
        print(f"{err.name} is not installed. Run: pip install {err.name}")
        return 2
    finally:
        from desk.observability import flush
        flush()
    if args.trace:
        print(trace.dumps())
    return 0


if __name__ == "__main__":
    sys.exit(main())
