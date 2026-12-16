"""
@file backend/app/acp/permissions.py
@description An ÆHub approval as an ACP permission request, and the editor's
answer as a decision (ADR-098).

The rules of ADR-023, ADR-037 and ADR-091 do not change because the
question is asked in an editor:

- only "allow once" and "reject" are offered. ÆHub never remembers a yes,
  so there is no `allow_always`, and no `reject_always` either: the next
  call is asked again like in the Nucleo;
- the request shows the exact call: the tool, its risk and all of its
  arguments, as read from the parked run (`GET /api/approvals`). When they
  cannot be read nothing is asked in the editor: the owner decides in ÆHub;
- only the answer `selected` with the allow option allows. A cancelled turn,
  an unknown option, a malformed answer or an error all deny.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

OPTION_ALLOW = "allow-once"
OPTION_REJECT = "reject-once"

Decision = Literal["allow", "deny"]

LABELS: dict[str, dict[str, str]] = {
    "it": {
        "allow": "Consenti una volta",
        "reject": "Rifiuta",
        "asks": "Aurora chiede il permesso di usare {tool} (rischio {risk}).",
        "arguments": "Argomenti esatti:",
        "estimate": "Stima del lavoro:",
        "elsewhere": (
            "Aurora aspetta la tua approvazione per {tool}, ma i dettagli esatti non si possono "
            "mostrare qui: approva o rifiuta in ÆHub."
        ),
    },
    "en": {
        "allow": "Allow once",
        "reject": "Reject",
        "asks": "Aurora asks permission to use {tool} (risk {risk}).",
        "arguments": "Exact arguments:",
        "estimate": "Estimate of the work:",
        "elsewhere": (
            "Aurora is waiting for your approval of {tool}, but the exact details cannot be shown "
            "here: allow or reject it in ÆHub."
        ),
    },
}

# Tool name fragments -> ACP ToolKind, the editor's icon. First match wins.
_KINDS: tuple[tuple[str, str], ...] = (
    (r"delete|remove|trash|unlink", "delete"),
    (r"move|rename", "move"),
    (r"write|edit|create|replace|append|save|patch|update", "edit"),
    (r"shell|python|exec|run_|command|terminal|sandbox|process", "execute"),
    (r"search|find|grep|query", "search"),
    (r"read|list|open|view|get_|show", "read"),
    (r"http|fetch|web|browse|download|url|mcp", "fetch"),
    (r"plan|think", "think"),
)

# Argument names that hold a file path, for the editor to follow the agent.
_PATH_KEYS = ("path", "file_path", "filepath", "target", "source", "destination", "directory")


def labels(language: str) -> dict[str, str]:
    return LABELS.get(language, LABELS["it"])


def tool_kind(tool: str) -> str:
    name = tool.lower()
    for pattern, kind in _KINDS:
        if re.search(pattern, name):
            return kind
    return "other"


def tool_locations(arguments: Any) -> list[dict[str, str]]:
    """Absolute paths among the arguments (POSIX or Windows), at most five."""
    if not isinstance(arguments, dict):
        return []
    found: list[dict[str, str]] = []
    for key in _PATH_KEYS:
        value = arguments.get(key)
        if isinstance(value, str) and _absolute(value) and len(found) < 5:
            found.append({"path": value})
    return found


def _absolute(path: str) -> bool:
    return (
        path.startswith("/") or bool(re.match(r"^[A-Za-z]:[\\/]", path)) or path.startswith("\\\\")
    )


def can_ask_here(approval: dict[str, Any]) -> bool:
    """Whether the exact call can be shown: only then may the editor allow it."""
    return isinstance(approval.get("arguments"), dict)


def describe(approval: dict[str, Any], language: str) -> str:
    text = labels(language)
    tool = str(approval.get("tool") or "?")
    risk = str(approval.get("risk") or "?").upper()
    lines = [text["asks"].format(tool=tool, risk=risk), "", text["arguments"]]
    lines.append(
        json.dumps(approval.get("arguments"), ensure_ascii=False, indent=2, sort_keys=True)
    )
    estimate = approval.get("estimate")
    if isinstance(estimate, dict) and estimate:
        lines += ["", text["estimate"], json.dumps(estimate, ensure_ascii=False, sort_keys=True)]
    return "\n".join(lines)


def elsewhere(approval: dict[str, Any], language: str) -> str:
    return labels(language)["elsewhere"].format(tool=str(approval.get("tool") or "?"))


def permission_request(
    session_id: str,
    tool_call_id: str,
    approval: dict[str, Any],
    language: str,
) -> dict[str, Any]:
    """The params of `session/request_permission` for one pending approval."""
    text = labels(language)
    tool = str(approval.get("tool") or "?")
    tool_call: dict[str, Any] = {
        "toolCallId": tool_call_id,
        "title": tool,
        "kind": tool_kind(tool),
        "status": "pending",
        "rawInput": approval.get("arguments"),
        "content": [
            {"type": "content", "content": {"type": "text", "text": describe(approval, language)}}
        ],
    }
    locations = tool_locations(approval.get("arguments"))
    if locations:
        tool_call["locations"] = locations
    return {
        "sessionId": session_id,
        "toolCall": tool_call,
        "options": [
            {"optionId": OPTION_ALLOW, "name": text["allow"], "kind": "allow_once"},
            {"optionId": OPTION_REJECT, "name": text["reject"], "kind": "reject_once"},
        ],
    }


def decision_of(answer: Any) -> tuple[Decision, bool]:
    """
    The decision in the editor's answer, and whether the turn was cancelled.
    Anything but the allow option, selected, is a "no".
    """
    outcome = answer.get("outcome") if isinstance(answer, dict) else None
    if not isinstance(outcome, dict):
        return "deny", False
    if outcome.get("outcome") == "cancelled":
        return "deny", True
    if outcome.get("outcome") == "selected" and outcome.get("optionId") == OPTION_ALLOW:
        return "allow", False
    return "deny", False


__all__ = [
    "LABELS",
    "OPTION_ALLOW",
    "OPTION_REJECT",
    "can_ask_here",
    "decision_of",
    "describe",
    "elsewhere",
    "labels",
    "permission_request",
    "tool_kind",
    "tool_locations",
]
