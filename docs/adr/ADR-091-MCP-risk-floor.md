# ADR-091: MCP risk floor

## Status
**Accepted** (2026-12-09). Refines decision 4 of ADR-033: the owner still decides, but only above a floor. Records a rule that already shipped with the 1.0 work; the owner chose to keep it.

## Context
- ADR-033 started every MCP tool at **high** risk (approval on every call) and let the owner lower any tool to medium or low from TOOLS. The server's `annotations` did not count: they are third-party text.
- Lowering a tool that writes, sends or deletes is one careless click away from letting an outside server's tool act with no human in the loop. The owner cannot see what a remote tool really does either; only its name, description and annotations.
- The 1.0 work added a floor in `mcp_bridge.py` and a check in `PUT /api/settings`, without an ADR. This one records it.

## Decision
1. **Every MCP tool has a floor**, computed when the server lists it (`MCPSkillWrapper.bind_remote_tool`):
   - **low** only when all three hold:
     - the server declares it read-only (`readOnlyHint: true`) and not destructive (`destructiveHint` not `true`);
     - its name starts with a read verb, as a whole word: `get`, `list`, `read`, `search`, `find`, `lookup`, `describe` (camelCase is split: `listIssues` → `list`, `issues`);
     - no word of its name is sensitive: `delete`, `write`, `send`, `unlock`, `execute`, `upload`, `export`, `create`, `update`, `password`, `token`, `secret`;
   - **high** otherwise.
2. **The risk in force is the higher of the owner's choice and the floor.** Without a choice it stays high, so nothing changes until the owner acts: a server's hint alone never lowers a tool. A tool whose floor is high stays high whatever is stored.
3. **Lowering is refused at the API** (`PUT /api/settings`, `AEHUB_MCP_TOOL_RISK`):
   - below the floor: 422, «must keep its minimum risk level»;
   - above the floor but lower than before: 422 unless the request says `confirm_mcp_downgrade: true`, which the TOOLS page sends after asking the owner.

   Raising a risk needs nothing.
4. **Unchanged from ADR-033:** an MCP tool's output stays untrusted whatever its risk, and a risk change applies from the next run without reconnecting.

## Consequences
- The server's annotations now count, but only as a **necessary** condition, never a sufficient one: a server that lies about `readOnlyHint` gains nothing unless its tool is also named as a plain read, and even then the owner must lower it and confirm.
- A read named outside the verbs (for example `fetch_page` or `issues`) stays high; the owner approves each call. The list grows only by a new ADR.
- Tests: `tests/security/test_mcp_hardening.py` (the naming rule, a destructive hint cancelling a read-only hint), `tests/agent_engine/test_mcp_client.py` (a read-only tool lowered, a tool that is not one kept high), `tests/agent_engine/test_settings_onboarding.py` (the API refusing below the floor and without the confirmation).
- Threat model: T26.

## Alternatives considered
- **ADR-033 as it was** (the owner lowers anything): one click from an unsupervised write by a third-party tool.
- **Trust `readOnlyHint` alone:** third-party text; a server could declare a delete read-only.
- **Never lower an MCP tool:** an approval on every read of a calendar or a page is noise, and noise trains the owner to approve without reading.
