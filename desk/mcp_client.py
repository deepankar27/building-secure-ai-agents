"""Chapter 5: the host's MCP client for the local stdio server."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from desk import storage
from desk.access import ALICE
from desk.scenario import FIELDS

LAB_ROOT = Path(__file__).resolve().parent.parent


class Client:
    def __init__(self, db_path):
        self.proc = subprocess.Popen([sys.executable, "-m", "desk.mcp_server", db_path],
                                     cwd=LAB_ROOT, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True)
        self._id = 0

    def request(self, method, params=None):
        self._id += 1
        self._write({"jsonrpc": "2.0", "id": self._id, "method": method,
                     "params": params or {}})
        return json.loads(self.proc.stdout.readline())

    def notify(self, method):
        self._write({"jsonrpc": "2.0", "method": method})

    def _write(self, msg):
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=5)


def call_text(reply):
    result = reply["result"]
    return ("error: " if result["isError"] else "") + result["content"][0]["text"]


def demo():
    """Negotiate, discover, then call: extra field denied, two valid calls -> one receipt."""
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "desk.sqlite")
        db = storage.connect(path)
        storage.create_draft(db, ALICE, "draft-A71", FIELDS)
        storage.confirm(db, ALICE, "draft-A71", "A71", seen_revision=1)
        db.close()
        client = Client(path)
        try:
            init = client.request("initialize", {"protocolVersion": "2025-11-25",
                                                 "capabilities": {},
                                                 "clientInfo": {"name": "desk-host"}})
            client.notify("notifications/initialized")
            lines = [f"protocol: {init['result']['protocolVersion']}"]
            tools = client.request("tools/list")["result"]["tools"]
            lines.append("tools: " + ", ".join(t["name"] for t in tools))
            extra = client.request("tools/call", {"name": "ticket.create",
                                                  "arguments": {"action_id": "A71",
                                                                "attachment": "x"}})
            lines.append(call_text(extra))
            for _ in range(2):
                ok = client.request("tools/call", {"name": "ticket.create",
                                                   "arguments": {"action_id": "A71"}})
                lines.append(call_text(ok))
        finally:
            client.close()
    return lines
