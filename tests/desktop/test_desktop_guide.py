"""
@file tests/desktop/test_desktop_guide.py
@description The documentation in the desktop app (roadmap point 15,
ADR-115), on the system it runs on.

The installed app does not run from the repository: desktop/scripts/bundle.py
copies docs/ beside backend/ in the app's resources, and the engine starts
with `python -I`. Where that goes wrong:

- docs/ left out of the bundle, or found only from the repository;
- an install folder with spaces and non-ASCII letters (C:\\Users\\Renée);
- a path too long for Windows (MAX_PATH) under the per-user install folder;
- in a real browser on the static export, the GUIDE page: the pages, a
  search, a hit that opens its heading, a link to another page, the
  pictures through the API; Italian on a narrow window and English on a
  wide one; no grey dialog, no page error, nothing wider than the window.

The browser part needs the desktop suite's Postgres and Chromium.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_harness import (  # noqa: E402 - the folder is put on the path above
    AVAILABLE,
    BROWSER_REASON,
    EXPORT,
    Engine,
    FakeModelServer,
    browser_ready,
    pg_ctl_status,
    require_or_skip_reason,
    running_engine,
    wait_for,
)

ROOT = Path(__file__).resolve().parents[2]
BUNDLE_SCRIPT = ROOT / "desktop" / "scripts" / "bundle.py"
SHOTS = Path(os.environ.get("AEHUB_SCREENSHOTS", "")) if os.environ.get("AEHUB_SCREENSHOTS") else None
WINDOWS_RESOURCES = "C:\\Users\\" + "u" * 20 + "\\AppData\\Local\\AEHub\\resources\\"
WINDOWS_MAX_PATH = 260

TEXT: Dict[str, Dict[str, str]] = {
    "it": {"title": "GUIDA", "search": "Cerca nella guida", "contents": "In questa pagina", "pages": "Pagine"},
    "en": {"title": "GUIDE", "search": "Search the guide", "contents": "On this page", "pages": "Pages"},
}


def _bundle_module() -> Any:
    spec = importlib.util.spec_from_file_location("desktop_bundle", BUNDLE_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def resources(tmp_path_factory) -> Path:
    """backend/ and docs/ as the installer carries them, in a folder like C:\\Users\\Renée\\…"""
    out = tmp_path_factory.mktemp("install") / "Programmi di Renée Æ" / "resources"
    out.mkdir(parents=True)
    bundle = _bundle_module()
    bundle.bundle_backend(out)
    bundle.bundle_docs(out)
    return out


def test_the_installer_carries_every_page_and_picture(resources):
    source = ROOT / "docs"
    wanted = sorted(
        path.relative_to(source).as_posix()
        for path in source.rglob("*")
        if path.is_file() and path.suffix.lower() in {".md", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
    )
    carried = sorted(path.relative_to(resources / "docs").as_posix() for path in (resources / "docs").rglob("*") if path.is_file())

    assert carried == wanted
    assert "developers/api.md" in carried and "user/guide.md" in carried
    # Nothing but pages and pictures: no generated JSON, no script.
    assert not [name for name in carried if name.endswith((".json", ".svg", ".py", ".html"))]


def test_the_installed_engine_finds_the_docs_beside_it_in_isolated_mode(resources, tmp_path):
    """As the app starts it: python -I, from another folder, only the bundle on the path."""
    script = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(resources / 'backend')!r})\n"
        "from app.manual import library\n"
        "found = library.search('GET /api/runs', 3, ('developers',))\n"
        "item, heading, text, cut = library.section(found[0].path, found[0].anchor)\n"
        "print(json.dumps({'root': str(library.root()), 'file': library.__file__, 'pages': len(library.pages()),\n"
        "    'hit': [found[0].path, found[0].anchor], 'text': text[:200]}))\n"
    )
    # python -I ignores PYTHONIOENCODING: on Windows stdout is the ANSI code page,
    # so the answer is ASCII JSON (non-ASCII letters as \\u escapes).
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    environment.pop("PYTHONPATH", None)
    environment.pop("AEHUB_DOCS_DIR", None)
    done = subprocess.run(  # noqa: S603 - the test's own interpreter
        [sys.executable, "-I", "-c", script],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    answer = json.loads(done.stdout.strip().splitlines()[-1])

    # resolve(): on Windows a temporary folder may be named in its short form (RUNNER~1).
    assert Path(answer["root"]).resolve() == (resources / "docs").resolve()
    assert Path(answer["file"]).resolve().is_relative_to((resources / "backend").resolve())
    assert answer["pages"] == len(list((ROOT / "docs").rglob("*.md")))
    assert answer["hit"] == ["developers/api.md", "get-apiruns"]
    assert "GET /api/runs" in answer["text"]


def test_no_page_is_too_long_for_windows_under_the_install_folder():
    too_long = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "docs").rglob("*")
        if path.is_file() and len(WINDOWS_RESOURCES + str(path.relative_to(ROOT)).replace("/", "\\")) >= WINDOWS_MAX_PATH
    ]
    assert too_long == []


def _launch(playwright: Any) -> Any:
    try:
        return playwright.chromium.launch()
    except Exception:
        fixed = "/opt/pw-browsers/chromium"
        if os.path.exists(fixed):
            return playwright.chromium.launch(executable_path=fixed)
        raise


def _shot(page: Any, name: str) -> None:
    if SHOTS is not None:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.add_style_tag(content="header { position: static !important; }")
        page.screenshot(path=str(SHOTS / name), animations="disabled")


@pytest.mark.skipif(not AVAILABLE, reason=require_or_skip_reason())
@pytest.mark.skipif(not browser_ready(), reason=BROWSER_REASON)
@pytest.mark.parametrize(("language", "size"), [("it", (360, 800)), ("en", (1280, 900))], ids=["italian-narrow", "english"])
def test_the_guide_page_in_the_app(tmp_path, resources, language, size):
    from playwright.sync_api import expect, sync_playwright

    say = TEXT[language]
    home = tmp_path / "home di Renée Æ"
    home.mkdir(parents=True)

    with FakeModelServer() as model:
        engine = Engine(
            tmp_path,
            model,
            EXPORT,
            env={"HOME": str(home), "USERPROFILE": str(home), "AEHUB_DOCS_DIR": str(resources / "docs")},
        )
        with running_engine(engine), sync_playwright() as playwright:
            browser = _launch(playwright)
            context = browser.new_context(
                locale="it-IT" if language == "it" else "en-US", viewport={"width": size[0], "height": size[1]}
            )
            context.add_init_script(f"try {{ localStorage.setItem('aehub.language', {json.dumps(language)}); }} catch (e) {{}}")
            page = context.new_page()
            errors: List[str] = []
            dialogs: List[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))

            try:
                page.goto(engine.launch_url)
                page.wait_for_url(f"{engine.origin}/control-plane**")
                assert context.request.put(
                    f"{engine.origin}/api/settings", data={"values": {"AEHUB_UI_LANGUAGE": language}}
                ).ok
                # The engine answers 127.0.0.1: the guide is served.
                index = context.request.get(f"{engine.origin}/api/manual").json()
                assert index["available"] is True and len(index["pages"]) > 50

                page.goto(f"{engine.origin}/control-plane/guide/")
                expect(page.get_by_role("heading", name=say["title"], exact=True)).to_be_visible(timeout=30_000)
                article = page.get_by_test_id("guide-page")
                expect(article.get_by_role("heading", level=1).first).to_be_visible(timeout=30_000)

                # The user guide's pictures come through the API.
                pictures = article.get_by_role("img")
                if pictures.count():
                    expect(pictures.first).to_have_attribute("src", re.compile(r"^blob:"), timeout=30_000)

                overflow = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
                assert overflow <= 0, f"{overflow} px wider than the window"
                _shot(page, f"guide-{language}-{size[0]}.png")

                # A search: the API reference's heading, opened at its anchor.
                page.get_by_role("searchbox", name=say["search"]).fill("GET /api/runs")
                hit = page.get_by_role("button", name="GET /api/runs").first
                expect(hit).to_be_visible(timeout=30_000)
                _shot(page, f"guide-search-{language}-{size[0]}.png")
                hit.click()
                target = page.locator("[id='get-apiruns']")
                expect(target).to_be_visible(timeout=30_000)
                assert "page=developers%2Fapi.md" in page.url and page.url.endswith("#get-apiruns")
                expect(target).to_be_in_viewport()

                # Back returns to the first page.
                page.go_back()
                expect(page.locator("[id='get-apiruns']")).to_have_count(0, timeout=30_000)

                # A page with a non-ASCII heading opens at it from the address.
                page.goto(f"{engine.origin}/control-plane/guide/?page=developers%2Fapi.md#get-apiruns")
                expect(page.locator("[id='get-apiruns']")).to_be_visible(timeout=30_000)

                # A page that does not exist is said so.
                page.goto(f"{engine.origin}/control-plane/guide/?page=..%2Fbackend%2Fmain.py")
                expect(page.get_by_role("alert")).to_be_visible(timeout=30_000)

                assert model.requests == [], "reading the guide must not call a model"
            finally:
                context.close()
                browser.close()

            assert errors == [] and dialogs == []

    wait_for(lambda: not pg_ctl_status(engine.data_dir) or None, 30, "Postgres to stop")
