"""
@file tests/agent_engine/test_trash_api.py
@description The trash and MCP routes of TOOLS (N5, Z10): only the owner sees,
restores and empties the trash; an item that is gone is a clear error, and
so is reconnecting the MCP servers for someone else.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.api import tools as tools_api
from app.core.security import Principal, RoleEnum
from app.files import trash

OWNER = Principal(id="owner", role=RoleEnum.ADMIN, workspace_id="default-workspace")
GUEST = Principal(id="guest", role=RoleEnum.USER, workspace_id="default-workspace")


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "work"
    folder.mkdir()
    monkeypatch.setenv("AEHUB_ALLOWED_DIRS", str(folder))
    monkeypatch.setenv("AEHUB_TRASH_DAYS", "30")
    return folder


async def test_the_owner_sees_restores_and_empties_the_trash(work):
    notes = work / "notes.txt"
    notes.write_text("hello", encoding="utf-8")
    old = work / "old"
    old.mkdir()
    (old / "a.txt").write_text("abc", encoding="utf-8")
    first = trash.move_to_trash(notes)
    trash.move_to_trash(old)

    listed = await tools_api.list_trash(principal=OWNER)
    assert listed["days"] == 30
    assert {item["original"] for item in listed["items"]} == {str(notes), str(old)}
    assert {item["kind"] for item in listed["items"]} == {"file", "folder"}

    assert await tools_api.restore_trash_item(first.id, principal=OWNER) == {"restored": str(notes)}
    assert notes.read_text(encoding="utf-8") == "hello"

    # Restoring it twice: it is no longer in the trash.
    with pytest.raises(HTTPException) as again:
        await tools_api.restore_trash_item(first.id, principal=OWNER)
    assert again.value.status_code == 409

    assert await tools_api.empty_trash(principal=OWNER) == {"removed": 1}
    assert (await tools_api.list_trash(principal=OWNER))["items"] == []


async def test_one_item_is_removed_and_a_missing_one_is_not_found(work):
    item = work / "draft.txt"
    item.write_text("draft", encoding="utf-8")
    moved = trash.move_to_trash(item)

    assert await tools_api.remove_trash_item(moved.id, principal=OWNER) == {"removed": moved.id}
    with pytest.raises(HTTPException) as missing:
        await tools_api.remove_trash_item(moved.id, principal=OWNER)
    assert missing.value.status_code == 404


@pytest.mark.parametrize(
    "call",
    [
        lambda: tools_api.list_trash(principal=GUEST),
        lambda: tools_api.restore_trash_item("x", principal=GUEST),
        lambda: tools_api.remove_trash_item("x", principal=GUEST),
        lambda: tools_api.empty_trash(principal=GUEST),
        lambda: tools_api.refresh_mcp(principal=GUEST),
    ],
)
async def test_only_the_owner_touches_the_trash_and_the_mcp_servers(work, call):
    with pytest.raises(HTTPException) as refused:
        await call()
    assert refused.value.status_code == 403
    assert "Only the owner" in refused.value.detail


async def test_the_owner_reconnects_the_mcp_servers(monkeypatch):
    from app.skills import mcp_bridge

    async def refresh():
        return [{"name": "files", "status": "connected", "tools": 3}]

    monkeypatch.setattr(mcp_bridge, "refresh_mcp_servers", refresh)
    assert await tools_api.refresh_mcp(principal=OWNER) == {
        "servers": [{"name": "files", "status": "connected", "tools": 3}]
    }
