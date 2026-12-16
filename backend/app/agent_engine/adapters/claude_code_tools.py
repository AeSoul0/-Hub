"""
@file backend/app/agent_engine/adapters/claude_code_tools.py
@description The tools of a run as Claude Code sees them (provider
`claude-code`, ADR-100): a minimal MCP server on stdin and stdout that only
lists them.

    python -I claude_code_tools.py <tools.json>

Claude Code learns the tools it may propose from MCP servers. ÆHub runs no
tool there: the model's calls are read from Claude Code's output and go to
the Tool Gateway like every other provider's (policy, approvals, budget,
audit). So `tools/list` answers the definitions of the file, and
`tools/call` always answers an error: with `--permission-prompts none` the
call is refused before it gets here anyway.

Only the standard library: the server starts in a fraction of a second.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, TextIO

PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "aehub"
NOT_HERE = "ÆHub runs this tool itself, after its own checks: it is never run inside Claude Code."


def answer(request: Dict[str, Any], tools: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The answer to one JSON-RPC message; None for a notification."""
    method = request.get("method")
    request_id = request.get("id")
    if request_id is None:
        return None
    if method == "initialize":
        result: Dict[str, Any] = {
            "protocolVersion": (request.get("params") or {}).get("protocolVersion")
            or PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": "1"},
        }
    elif method == "tools/list":
        result = {"tools": tools}
    elif method == "tools/call":
        result = {"content": [{"type": "text", "text": NOT_HERE}], "isError": True}
    elif method == "ping":
        result = {}
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Unknown method {method}"},
        }
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(tools: List[Dict[str, Any]], stdin: TextIO, stdout: TextIO) -> None:
    """Answer each line until stdin closes."""
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = answer(request, tools) if isinstance(request, dict) else None
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: claude_code_tools <tools.json>\n")
        return 2
    with open(argv[1], encoding="utf-8") as source:
        tools = json.load(source)
    serve(tools, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
