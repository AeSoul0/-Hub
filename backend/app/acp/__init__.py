"""
@file backend/app/acp/__init__.py
@description Aurora as an Agent Client Protocol agent (ADR-098).

An editor that speaks ACP (agentclientprotocol.com, protocol version 1)
starts `backend/acp.py` and talks JSON-RPC to it over stdin and stdout. The
process is a bridge: it signs in to the running ÆHub with a device key and
sends every prompt to the same command endpoint as the Nucleo. Runs, tool
policy, approvals, budgets and the audit stay in the backend.

- jsonrpc.py: newline-delimited JSON-RPC 2.0 over the process's pipes;
- backend.py: the HTTP client of the running ÆHub;
- permissions.py: an ÆHub approval as an ACP permission request, and back;
- turns.py: one prompt turn, from the command to its stop reason;
- agent.py: the ACP methods;
- credentials.py: where ÆHub runs and the device key the bridge uses.
"""

from __future__ import annotations

# The ACP major version this agent speaks.
PROTOCOL_VERSION = 1

__all__ = ["PROTOCOL_VERSION"]
