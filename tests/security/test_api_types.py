"""
@file tests/security/test_api_types.py
@description Z3: the frontend and the backend agree on fields and types, not
only on routes (ADR-050).

- every route that answers JSON declares its body: a Shape (app/api/shapes.py)
  in the OpenAPI schema, with no undeclared fields (`additionalProperties:
  false`), or a list of them;
- the routes still to declare are in UNTYPED, and the list only shrinks: a
  route typed now must leave it;
- frontend/openapi.json is the schema of this backend, and the frontend's
  types (frontend/src/lib/api/gen/schema.ts) are generated from it; CI
  regenerates them and fails when they differ (scripts/export_openapi.py).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional

import main

REPO = Path(__file__).resolve().parents[2]

# Routes in the schema that do not answer JSON, and what they answer instead.
# (The desktop launch and FastAPI's own pages are not in the schema.)
NOT_JSON = {
    "GET /api/events": "a stream of server-sent events",
    "GET /api/voice/wake/{model}": "a wake word model file",
    "GET /api/system/events/export": "a JSON Lines file to download",
    "GET /api/google/callback": "a page that closes the Google sign-in",
}

# Still to declare (Z3): each answers JSON with fields the schema does not name.
UNTYPED = {
    "GET /api/approvals",
    "POST /api/approvals/{approval_id}",
    "POST /api/auth/login",
    "POST /api/auth/logout",
    "GET /api/auth/verify",
    "GET /api/documents",
    "GET /api/documents/passage",
    "GET /api/documents/search",
    "POST /api/documents/sync",
    "POST /api/documents/upload",
    "GET /api/home",
    "POST /api/home/broker/check",
    "PUT /api/home/devices",
    "POST /api/home/devices/{device_id}/command",
    "POST /api/home/devices/{device_id}/state",
    "DELETE /api/memory",
    "GET /api/memory",
    "POST /api/memory",
    "POST /api/memory/reembed",
    "DELETE /api/memory/{memory_id}",
    "PUT /api/memory/{memory_id}",
    "POST /api/orchestrator/ask",
    "POST /api/orchestrator/listen",
    "GET /api/runs",
    "GET /api/runs/live",
    "POST /api/runs/resume",
    "GET /api/runs/stats",
    "POST /api/runs/stop-all",
    "GET /api/runs/{run_id}",
    "POST /api/runs/{run_id}/cancel",
    "GET /api/runs/{run_id}/events",
    "GET /api/settings",
    "PUT /api/settings",
    "POST /api/settings/onboarding",
    "GET /api/settings/provider-models/{provider}",
    "GET /api/skills",
    "POST /api/skills/import",
    "DELETE /api/skills/{skill_id}",
    "GET /api/skills/{skill_id}",
    "PUT /api/skills/{skill_id}",
    "GET /api/system",
    "POST /api/system/access-key/rotate",
    "GET /api/system/evals",
    "POST /api/system/evals",
    "GET /api/system/events",
    "GET /api/system/logs",
    "GET /api/system/timings",
    "POST /api/system/updates/check",
    "GET /api/tools",
    "POST /api/tools/mcp/refresh",
    "DELETE /api/tools/trash",
    "GET /api/tools/trash",
    "DELETE /api/tools/trash/{item_id}",
    "POST /api/tools/trash/{item_id}/restore",
}


def _schema() -> dict:
    return main.app.openapi()


def _body(operation: dict) -> Optional[dict]:
    """The JSON schema of the successful answer, if the operation declares one."""
    for status, response in operation.get("responses", {}).items():
        if status.startswith("2"):
            return response.get("content", {}).get("application/json", {}).get("schema")
    return None


def _declared(body: Optional[dict], components: Dict[str, dict]) -> bool:
    """A Shape, or a list of Shapes: named fields and nothing else."""
    if not body:
        return False
    if body.get("type") == "array":
        return _declared(body.get("items"), components)
    reference = body.get("$ref", "")
    if not reference:
        return False
    component = components[reference.rsplit("/", 1)[-1]]
    return component.get("additionalProperties") is False and bool(component.get("properties"))


def _operations():
    schema = _schema()
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            yield f"{method.upper()} {path}", operation, schema.get("components", {}).get("schemas", {})


def test_every_json_route_declares_its_body():
    undeclared = sorted(
        name
        for name, operation, components in _operations()
        if name not in NOT_JSON and name not in UNTYPED and not _declared(_body(operation), components)
    )
    assert not undeclared, (
        "Routes that answer JSON without declaring it: give each a response_model "
        f"made of Shapes (app/api/shapes.py): {undeclared}"
    )


def test_the_untyped_list_only_shrinks():
    operations = {name: (operation, components) for name, operation, components in _operations()}
    for name in UNTYPED:
        assert name in operations, f"{name} is not a route any more: remove it from UNTYPED"
        operation, components = operations[name]
        assert not _declared(_body(operation), components), f"{name} is declared now: remove it from UNTYPED"
    for name in NOT_JSON:
        assert name in operations, f"{name} is not a route any more: remove it from NOT_JSON"


def test_the_frontend_has_the_schema_of_this_backend():
    committed = json.loads((REPO / "frontend" / "openapi.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(_schema())), (
        "frontend/openapi.json differs from the backend: run python scripts/export_openapi.py, "
        "then npm run api:types in frontend/, and update the frontend to the new types"
    )
