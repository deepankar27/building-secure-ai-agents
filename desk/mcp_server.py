"""Chapter 5: a minimal MCP tool server over stdio (protocol 2025-11-25).

Newline-delimited JSON-RPC 2.0 on stdin/stdout, as the MCP stdio transport
specifies. It implements only what the exercise needs: `initialize`,
`notifications/initialized`, `tools/list`, and `tools/call` for one reviewed
tool, `ticket.create`. The call carries only an approved action ID; the server
reloads the stored, confirmed fields itself and sends through the worker.

    python3 -m desk.mcp_server <sqlite-path>
"""

import json
import sys

from desk import storage, worker
from desk.access import Denied
from desk.provider import FakeProvider

PROTOCOL = "2025-11-25"
TOOL = {
    "name": "ticket.create",
    "description": "File the confirmed ticket draft for an approved action.",
    "inputSchema": {"type": "object", "properties": {"action_id": {"type": "string"}},
                    "required": ["action_id"], "additionalProperties": False},
}


def handle(msg, db, provider):
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                "serverInfo": {"name": "desk-ticket-server", "version": "3"}}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        args = params.get("arguments") or {}
        if params.get("name") != TOOL["name"]:
            return _tool_error("unknown tool")
        if set(args) != {"action_id"}:
            return _tool_error("tool fields denied")
        try:
            receipt = worker.send(db, provider, args["action_id"])
        except Denied as error:
            return _tool_error(str(error))
        return {"content": [{"type": "text", "text": receipt}], "isError": False}
    raise KeyError(method)


def _tool_error(text):
    return {"content": [{"type": "text", "text": text}], "isError": True}


def main(path):
    db, provider = storage.connect(path), FakeProvider(path + ".provider")
    for line in sys.stdin:
        msg = json.loads(line)
        if "id" not in msg:                 # a notification: no reply
            continue
        try:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg, db, provider)}
        except KeyError:
            reply = {"jsonrpc": "2.0", "id": msg["id"],
                     "error": {"code": -32601, "message": "method not found"}}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1])
