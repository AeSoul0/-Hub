"""
@file backend/app/skills/mcp_protocol.py
@description What the MCP client does with a server's answers, as the
2026-07-28 specification has it (ADR-097).

- **A call on its own connection.** Every call opens a connection of its
  own (ADR-033), so the SDK has not listed the tool there. Without its
  listing it would list the server again before validating the result, and
  validate it against whatever schema the server sends then. The tool's
  listing checked at discovery is given to the connection instead: the
  structured result is validated against that output schema, and the
  tool's `x-mcp-header` parameters go out as `Mcp-Param-*` headers.
- **Input required.** A 2026-07-28 server may answer a call with
  `input_required` (a form or a page for the user, the former elicitation).
  ÆHub offers no such channel during a run: the call fails with a sentence
  that says so, never with the SDK's internals.
- **The text of a result**, for the model: images and binary resources are
  named, not passed on, and hidden characters are removed (ADR-094).
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from .mcp_schema import visible_text

logger = logging.getLogger(__name__)

_INPUT_REQUIRED_SIGNS = (
    "input_required",
    "inputrequired",
    "elicitation/create",
    "no back-channel for server-initiated requests",
)


def known_listing(
    client: Any,
    remote_name: str,
    input_schema: Dict[str, Any],
    output_schema: Optional[Dict[str, Any]],
) -> bool:
    """
    Give a fresh connection the tool as it was listed and checked. False
    when this SDK has no way to take it (it then lists the server again
    itself, as before).
    """
    from mcp_types import ListToolsResult, Tool

    session = getattr(client, "session", None)
    absorb = getattr(session, "_absorb_tool_listing", None)
    if absorb is None:
        logger.warning("This MCP SDK cannot take a known tool listing: the server is listed again.")
        return False
    tool = Tool(
        name=remote_name,
        input_schema=input_schema or {"type": "object"},
        output_schema=output_schema,
    )
    absorb(ListToolsResult(tools=[tool]), complete=False)
    return True


def leaf_error(exc: BaseException) -> BaseException:
    """
    The error under the SDK's task groups: "unhandled errors in a TaskGroup"
    says nothing to the model or the owner; the first error inside does
    (an output that breaks its schema, a refused call...).
    """
    current = exc
    for _ in range(20):
        inner = getattr(current, "exceptions", None)
        if not inner:
            break
        current = inner[0]
    return current


def input_required(exc: BaseException) -> bool:
    """Whether a call failed because the server wanted input from the user."""
    seen: List[BaseException] = [exc]
    while seen:
        current = seen.pop()
        text = f"{type(current).__name__} {current}".lower()
        if any(sign in text for sign in _INPUT_REQUIRED_SIGNS):
            return True
        seen.extend(getattr(current, "exceptions", ()) or ())
        if current.__cause__ is not None and current.__cause__ is not current:
            seen.append(current.__cause__)
        if len(seen) > 50:
            break
    return False


def _result_text(result: Any) -> str:
    """
    The text of a tool result. Images and binary resources are named, not
    passed on.
    """
    from .mcp_bridge import MAX_OUTPUT_CHARS as limit

    parts: List[str] = []
    size = 0

    for item in getattr(result, "content", None) or []:
        if size > limit:
            # The rest would be cut by the output limit anyway (MCP-001).
            parts.append("[more content left out]")
            break
        kind = getattr(item, "type", "")
        if kind == "text":
            parts.append(item.text)
        elif kind == "resource":
            resource = item.resource
            text = getattr(resource, "text", None)
            parts.append(text if text is not None else f"[resource {resource.uri}]")
        elif kind == "resource_link":
            parts.append(f"[link {item.uri}]")
        else:
            parts.append(
                f"[{kind or 'content'} {getattr(item, 'mime_type', '')}]".replace(" ]", "]")
            )
        parts[-1] = parts[-1][: limit + 1]
        size += len(parts[-1])

    structured = getattr(result, "structured_content", None)
    if not parts and structured is not None:
        parts.append(json.dumps(structured, ensure_ascii=False, sort_keys=True)[: limit + 1])

    # What the owner reads in the run is what the model reads (ADR-094).
    return visible_text("\n".join(parts))


__all__ = ["_result_text", "input_required", "known_listing", "leaf_error"]
