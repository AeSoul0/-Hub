"""
@file tests/agent_engine/test_manual.py
@description The documentation in the app and for the models (roadmap point
15, ADR-115).

- the library: pages by group, headings outside code blocks with GitHub's
  anchors, search with accents and case ignored, one section at a time, cut
  at its limit; links, files outside the folder, pages too large and
  non-picture files are never read;
- the routes: only to this computer (loopback, and no proxy forwarding for
  another address), the session still required, a missing folder answered
  as not available, a picture served with its type and never an svg;
- the model's tools: search_docs (api_only keeps to the API reference) and
  read_docs, read-only, in the skill registry.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import manual as manual_api
from app.core.security import Principal, RoleEnum, resolve_principal
from app.manual import library
from app.skills import manual_skill
from app.skills.registry import skill_registry

OWNER = Principal(id="owner", role=RoleEnum.ADMIN, workspace_id="workspace-manual")
REPO_DOCS = Path(__file__).resolve().parents[2] / "docs"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

GUIDE = """# Guida di ÆHub

Testo iniziale.

## Perché la voce

La **voce** di Aurora parla italiano.

```markdown
## Not a heading
```

## Perché la voce

Una seconda sezione con lo stesso titolo.

![Lo schermo](../images/screen.png)
"""

API = """# ÆHub API

## `GET /api/runs`

The runs of the workspace.

## `POST /api/runs/{run_id}/cancel`

Stop a run.
"""


@pytest.fixture
def docs(tmp_path, monkeypatch):
    """A documentation folder with a path that is not ASCII, as a Windows user's may be."""
    folder = tmp_path / "Documenti di Žofia" / "docs"
    (folder / "user").mkdir(parents=True)
    (folder / "developers").mkdir()
    (folder / "images").mkdir()
    (folder / "user" / "guide.md").write_text(GUIDE, encoding="utf-8")
    (folder / "developers" / "api.md").write_text(API, encoding="utf-8")
    (folder / "README.md").write_text("# Read me\n\nStart here.\n", encoding="utf-8")
    (folder / "images" / "screen.png").write_bytes(PNG)
    (folder / "images" / "logo.svg").write_text("<svg onload='alert(1)'/>", encoding="utf-8")
    (tmp_path / "secret.md").write_text("# Secret\n\npassword\n", encoding="utf-8")
    monkeypatch.setenv("AEHUB_DOCS_DIR", str(folder))
    library._CACHE.clear()
    yield folder
    library._CACHE.clear()


def client(address: str = "127.0.0.1") -> TestClient:
    app = FastAPI()
    app.include_router(manual_api.router)
    app.dependency_overrides[resolve_principal] = lambda: OWNER
    return TestClient(app, client=(address, 50123))


# --- The library ----------------------------------------------------------------


def test_pages_come_by_group_with_their_titles(docs):
    pages = library.pages()

    assert [(page.group, page.path) for page in pages] == [
        ("user", "user/guide.md"),
        ("general", "README.md"),
        ("developers", "developers/api.md"),
    ]
    assert pages[0].title == "Guida di ÆHub"


def test_headings_skip_code_blocks_and_get_unique_anchors(docs):
    page = library.page("user/guide.md")

    assert [(heading.level, heading.slug) for heading in page.headings] == [
        (1, "guida-di-æhub"),
        (2, "perché-la-voce"),
        (2, "perché-la-voce-1"),
    ]
    assert library.slug("`GET /api/runs`") == "get-apiruns"
    assert library.slug("[Link](x.md) and **bold**") == "link-and-bold"


def test_search_ignores_accents_and_case_and_prefers_a_whole_heading(docs):
    hits = library.search("PERCHE la VOCE")

    assert hits[0].path == "user/guide.md"
    assert hits[0].anchor == "perché-la-voce"
    assert library.search("GET /api/runs")[0].anchor == "get-apiruns"
    assert library.search("voce", groups=("developers",)) == []
    assert library.search("  ") == []
    assert library.search("x") == []


def test_a_passage_reads_as_text_not_markdown(docs):
    assert library.readable("### `GET` [a](b) | x | y |\n|---|---|\n> **q**") == "GET a · x · y · q"
    assert library.readable("| a | b |\n| c | d |") == "a · b · c · d"
    hit = library.search("GET /api/runs")[0]
    assert "`" not in hit.snippet and "#" not in hit.snippet and hit.snippet.startswith("The runs")


def test_a_section_is_read_by_heading_or_anchor_and_cut_at_its_limit(docs, monkeypatch):
    _page, heading, text, cut = library.section("developers/api.md", "GET /api/runs")
    assert heading is not None and heading.slug == "get-apiruns"
    assert "The runs of the workspace." in text and "Stop a run" not in text and cut is False

    _page, heading, text, _cut = library.section("user/guide.md", "perché-la-voce-1")
    assert "seconda sezione" in text

    monkeypatch.setattr(library, "MAX_SECTION_CHARS", 10)
    _page, _heading, text, cut = library.section("user/guide.md")
    assert len(text) == 10 and cut is True

    with pytest.raises(library.ManualError):
        library.section("user/guide.md", "No such heading")


@pytest.mark.parametrize(
    "path",
    ["../secret.md", "user/../../secret.md", "/etc/passwd", "..\\secret.md", "", "user/missing.md", "user//guide.md"],
)
def test_nothing_outside_the_folder_is_read(docs, path):
    with pytest.raises(library.ManualError):
        library.page(path)


def test_links_large_pages_and_other_files_are_never_read(docs, tmp_path, monkeypatch):
    (docs / "big.md").write_text("# Big\n" + "x" * 50, encoding="utf-8")
    monkeypatch.setattr(library, "MAX_PAGE_BYTES", 20)
    try:
        os.symlink(tmp_path / "secret.md", docs / "linked.md")
    except (OSError, NotImplementedError):
        pass  # Windows without the right to make links: the rest still counts

    paths = {page.path for page in library.pages()}
    assert "big.md" not in paths and "linked.md" not in paths

    with pytest.raises(library.ManualError):
        library.image("images/logo.svg")
    with pytest.raises(library.ManualError):
        library.image("user/guide.md")
    assert library.image("images/screen.png") == (PNG, "image/png")


def test_a_page_changed_on_disk_is_read_again(docs):
    assert library.page("README.md").title == "Read me"
    target = docs / "README.md"
    target.write_text("# Leggimi, aggiornato\n", encoding="utf-8")
    os.utime(target, (target.stat().st_atime, target.stat().st_mtime + 5))

    assert library.page("README.md").title == "Leggimi, aggiornato"


def test_without_a_docs_folder_nothing_is_invented(tmp_path, monkeypatch):
    monkeypatch.setenv("AEHUB_DOCS_DIR", str(tmp_path / "missing"))

    assert library.root() is None and library.pages() == [] and library.search("voce") == []
    with pytest.raises(library.ManualError) as failure:
        library.page("user/guide.md")
    assert failure.value.status == 503


def test_the_repository_documentation_is_readable():
    """The real docs/: every page reads, and the API reference has its routes."""
    assert library.root() is not None and library.root().resolve() == REPO_DOCS.resolve()
    pages = library.pages()
    assert len(pages) > 50 and any(page.path == "developers/api.md" for page in pages)
    assert library.search("GET /api/runs", groups=("developers",))[0].path == "developers/api.md"


# --- The routes -------------------------------------------------------------------


def test_the_index_page_and_search_routes(docs):
    with client() as api:
        index = api.get("/api/manual").json()
        assert index["available"] is True
        assert [page["path"] for page in index["pages"]][:1] == ["user/guide.md"]

        page = api.get("/api/manual/page", params={"path": "user/guide.md"}).json()
        assert page["title"] == "Guida di ÆHub" and page["text"] == GUIDE
        assert [heading["slug"] for heading in page["headings"]][1:] == ["perché-la-voce", "perché-la-voce-1"]

        found = api.get("/api/manual/search", params={"q": "voce"}).json()
        assert found["hits"][0]["path"] == "user/guide.md"

        picture = api.get("/api/manual/image", params={"path": "images/screen.png"})
        assert picture.status_code == 200 and picture.headers["content-type"] == "image/png"
        assert picture.headers["x-content-type-options"] == "nosniff"

        assert api.get("/api/manual/image", params={"path": "images/logo.svg"}).status_code == 404
        assert api.get("/api/manual/page", params={"path": "../secret.md"}).status_code == 404


@pytest.mark.parametrize("address", ["127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost"])
def test_this_computer_may_read_the_guide(docs, address):
    with client(address) as api:
        assert api.get("/api/manual").status_code == 200


@pytest.mark.parametrize("address", ["192.168.1.20", "10.0.0.2", "testclient", "8.8.8.8"])
def test_another_computer_is_refused(docs, address):
    with client(address) as api:
        for route in ("/api/manual", "/api/manual/page?path=README.md", "/api/manual/search?q=voce"):
            answer = api.get(route)
            assert answer.status_code == 403, route
            assert "127.0.0.1" in answer.json()["detail"]


@pytest.mark.parametrize(
    "headers",
    [
        {"X-Forwarded-For": "203.0.113.5"},
        {"X-Forwarded-For": "127.0.0.1, 203.0.113.5"},
        {"X-Real-IP": "192.168.1.4"},
        {"Forwarded": 'for="[2001:db8::1]";proto=https'},
    ],
)
def test_a_request_a_local_proxy_forwarded_for_someone_else_is_refused(docs, headers):
    with client() as api:
        assert api.get("/api/manual", headers=headers).status_code == 403
        assert api.get("/api/manual", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 200


def test_the_routes_need_a_session():
    from main import app

    # Without the lifespan (no database): the /api/ middleware answers first.
    api = TestClient(app, client=("127.0.0.1", 50123))
    assert api.get("/api/manual").status_code == 401


def test_a_missing_folder_answers_not_available(tmp_path, monkeypatch):
    monkeypatch.setenv("AEHUB_DOCS_DIR", str(tmp_path / "missing"))
    with client() as api:
        assert api.get("/api/manual").json() == {"available": False, "groups": list(library.GROUPS), "pages": []}
        assert api.get("/api/manual/page", params={"path": "README.md"}).status_code == 503
        assert api.get("/api/manual/search", params={"q": "voce"}).status_code == 503


# --- The model's tools ----------------------------------------------------------------


def test_search_docs_and_read_docs(docs):
    found = asyncio.run(manual_skill.search_docs("GET /api/runs", api_only=True))
    assert "developers/api.md › `GET /api/runs` (#get-apiruns)" in found
    assert "user/guide.md" not in asyncio.run(manual_skill.search_docs("voce", api_only=True))

    read = asyncio.run(manual_skill.read_docs("developers/api.md", "GET /api/runs"))
    assert read.startswith("[developers/api.md › `GET /api/runs`]") and "Stop a run" not in read

    assert "No heading" in asyncio.run(manual_skill.read_docs("developers/api.md", "Nothing"))
    assert "No such page" in asyncio.run(manual_skill.read_docs("../secret.md"))
    assert "Nothing in the documentation" in asyncio.run(manual_skill.search_docs("zebra quantica"))


def test_the_tools_say_when_there_is_no_documentation(tmp_path, monkeypatch):
    monkeypatch.setenv("AEHUB_DOCS_DIR", str(tmp_path / "missing"))

    assert "not available" in asyncio.run(manual_skill.search_docs("voce"))
    assert "not available" in asyncio.run(manual_skill.read_docs("README.md"))


def test_the_tools_are_read_only_and_registered():
    skill_registry.load_from_package()
    for name in ("search_docs", "read_docs"):
        tool = skill_registry.get_tool_metadata(name)
        assert tool is not None, name
        assert tool.risk_level.value == "low" and tool.idempotent is True
        assert tool.modifies_files is False and tool.network_access is False
