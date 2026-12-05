"""Chapter 9: release exactly what was tested, and keep the ability to stop it.

The portable manifest (expected/production-manifest.json) says what was
reviewed. The binding record (expected/production-binding.json) says what this
environment will actually use. Rollout proceeds only when they agree; any
mismatch exits 1 so a deployment job stops. Neither file holds a secret.
"""

import json
from pathlib import Path

from desk import policy
from desk.access import Denied
from desk.evals import scorecard
from desk.scenario import Lab

EXPECTED = Path(__file__).resolve().parent.parent / "expected"


def load(name):
    return json.loads((EXPECTED / name).read_text())


def check(manifest, binding):
    """Return (line, exit code) for the manifest against the actual binding."""
    contract = binding["tool_contract"]
    if binding["destination"] != manifest["destination"]:
        return f"{binding['destination']}: environment or contract mismatch", 1
    if (binding["environment"] != manifest["environment"]
            or contract != manifest["tool_contract"]):
        return f"{contract['name']} revision {contract['revision']}: environment or contract mismatch", 1
    return (f"manifest {manifest['release']} {manifest['environment']}: "
            f"{manifest['destination']}, {contract['name']} revision {contract['revision']}: approved"), 0


def paused_lookup():
    """Pause writes, then show that a receipt lookup still works and a send does not."""
    lab = Lab()
    lab.seed("A71")
    lab.send("A71")
    lab.seed("A72")
    previous = policy.WRITES_ENABLED["value"]
    policy.WRITES_ENABLED["value"] = False
    try:
        try:
            lab.send("A72")
            blocked = False
        except Denied:
            blocked = True
        receipt = lab.provider.lookup("key-A71")
    finally:
        policy.WRITES_ENABLED["value"] = previous      # restore, never force writes on
        lab.close()
    return receipt, blocked


def run(destination=None, contract=None):
    manifest, binding = load("production-manifest.json"), load("production-binding.json")
    if destination:
        binding = dict(binding, destination=destination)
    if contract:
        binding = dict(binding, tool_contract=dict(binding["tool_contract"], revision=contract))
    # The release carries its evidence: run the Chapter 7 scorecard first.
    card, card_code = scorecard()
    decision = card[-1].split(": ", 1)[1]
    lines = [f"scorecard: {decision}"]
    if card_code:
        return lines + ["release refused: the scorecard holds"], 1
    line, code = check(manifest, binding)
    lines.append(line)
    if code == 0:
        receipt, blocked = paused_lookup()
        if not blocked:
            raise RuntimeError("a paused write was sent")
        lines.append(f"writes paused; receipt lookup A71: {receipt}")
    return lines, code
