"""
@file tests/desktop/test_desktop_drafts.py
@description The files a model makes stay drafts of their chat (roadmap
point 12, ADR-112), in the desktop app on the system it runs on: the real
engine with its own Postgres, a model that makes a file, a home folder with a
space and non-ASCII letters (as C:\\Users\\Renée), and a real Chromium on the
static export, Italian on a narrow window and English on a wide one.

- the model's file is a draft: nothing lands in the working folder or in
  Downloads by itself; the draft is in the data folder, under a hash;
- its name is cleaned (no character Windows refuses);
- the FILES tab lists it with its size; the preview formats the Markdown and
  never runs the script it contains;
- Save to computer copies it into Downloads, a second time as "(1)", never
  over the first; Delete asks in the app's own dialog, and the saved copy
  stays;
- no grey browser dialog, no page error.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_harness import (  # noqa: E402 - the folder is put on the path above
    AGENT_ON,
    AVAILABLE,
    BROWSER_REASON,
    CRITIC,
    EXPORT,
    Engine,
    FakeModelServer,
    browser_ready,
    configure_models,
    pg_ctl_status,
    require_or_skip_reason,
    running_engine,
    wait_for,
)

SHOTS = Path(os.environ.get("AEHUB_SCREENSHOTS", "")) if os.environ.get("AEHUB_SCREENSHOTS") else None

ASKED_NAME = "Résumé: piano?.md"
CLEAN_NAME = "Résumé_ piano_.md"
CONTENT = "# Piano della settimana\n\n- lunedì: spesa\n- martedì: palestra\n\n<script>alert('draft')</script>\n"
ANSWER = "Ho preparato il piano: è nelle bozze."


class DraftModel(FakeModelServer):
    """The worker makes a draft, then answers; the Critic accepts."""

    def answer(self, body: Dict[str, Any]) -> Dict[str, Any]:
        reply = super().answer(body)
        if body["model"] == CRITIC:
            return reply
        message: Dict[str, Any] = {"role": "assistant", "content": None}
        if any(item.get("role") == "tool" for item in body["messages"]):
            message["content"] = ANSWER
        else:
            message["tool_calls"] = [
                {
                    "id": "call_draft_1",
                    "type": "function",
                    "function": {"name": "create_draft", "arguments": json.dumps({"name": ASKED_NAME, "content": CONTENT})},
                }
            ]
        reply["choices"][0]["message"] = message
        return reply


TEXT: Dict[str, Dict[str, str]] = {
    "it": {
        "command": "Comando",
        "send": "INVIA",
        "ask": "Prepara un file con il programma della settimana",
        "tab": "FILE",
        "view": "Vista della conversazione",
        "list": "Bozze di questa conversazione",
        "preview": "Anteprima",
        "save": f"Salva {CLEAN_NAME} sul computer",
        "saved": "Salvato come ",
        "remove": f"Elimina {CLEAN_NAME}",
        "removeButton": "Elimina",
        "ask_remove": f"Eliminare la bozza {CLEAN_NAME}?",
        "removed": f"{CLEAN_NAME} eliminata.",
        "none": "Ancora nessuna bozza",
    },
    "en": {
        "command": "Command",
        "send": "SEND",
        "ask": "Create a file with the plan of the week",
        "tab": "FILES",
        "view": "Conversation view",
        "list": "Drafts of this conversation",
        "preview": "Preview",
        "save": f"Save {CLEAN_NAME} to computer",
        "saved": "Saved as ",
        "remove": f"Delete {CLEAN_NAME}",
        "removeButton": "Delete",
        "ask_remove": f"Delete the draft {CLEAN_NAME}?",
        "removed": f"{CLEAN_NAME} deleted.",
        "none": "No draft yet",
    },
}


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
        page.screenshot(path=str(SHOTS / name))


@pytest.mark.skipif(not AVAILABLE, reason=require_or_skip_reason())
@pytest.mark.skipif(not browser_ready(), reason=BROWSER_REASON)
@pytest.mark.parametrize(("language", "size"), [("it", (360, 800)), ("en", (1280, 900))], ids=["italian-narrow", "english"])
def test_a_models_file_is_a_draft_until_saved(tmp_path, language, size):
    from playwright.sync_api import expect, sync_playwright

    say = TEXT[language]
    home = tmp_path / "home di Renée Æ"
    downloads = home / "Downloads"
    downloads.mkdir(parents=True)

    with DraftModel() as model:
        engine = Engine(tmp_path, model, EXPORT, env={"HOME": str(home), "USERPROFILE": str(home)})
        with running_engine(engine), sync_playwright() as playwright:
            browser = _launch(playwright)
            context = browser.new_context(
                locale="it-IT" if language == "it" else "en-US", viewport={"width": size[0], "height": size[1]}
            )
            context.add_init_script(f"try {{ localStorage.setItem('aehub.language', {json.dumps(language)}); }} catch (e) {{}}")
            context.add_init_script(AGENT_ON)
            page = context.new_page()
            errors: List[str] = []
            dialogs: List[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))

            def put(path: str, body: Dict[str, Any]) -> Any:
                return context.request.put(f"{engine.origin}{path}", data=body).json()

            try:
                page.goto(engine.launch_url)
                page.wait_for_url(f"{engine.origin}/control-plane**")
                configure_models(put, lambda path: context.request.post(f"{engine.origin}{path}").json())
                assert context.request.put(
                    f"{engine.origin}/api/settings", data={"values": {"AEHUB_UI_LANGUAGE": language}}
                ).ok

                page.goto(f"{engine.origin}/")
                command = page.get_by_role("textbox", name=say["command"])
                expect(command).to_be_editable(timeout=30_000)
                command.fill(say["ask"])
                page.get_by_role("button", name=say["send"]).click()
                expect(page.get_by_text(ANSWER).first).to_be_visible(timeout=60_000)
                first = next(request for request in model.requests if request["model"] != CRITIC)
                assert "create_draft" in json.dumps(first.get("tools") or []), "the model may make a draft"

                # A draft, not a file of the computer.
                assert list(downloads.iterdir()) == []
                assert not list(tmp_path.glob("workspace/**/*.md"))
                stored = list((engine.data_dir / "drafts").rglob("*.md"))
                assert [path.name for path in stored] == [CLEAN_NAME]
                assert "owner" not in str(stored[0].parent.name)

                tab = page.get_by_role("group", name=say["view"]).get_by_role("button", name=re.compile(f"^{say['tab']}"))
                expect(tab).to_contain_text("1", timeout=30_000)
                tab.click()
                listed = page.get_by_role("list", name=say["list"])
                card = listed.get_by_role("listitem").filter(has_text=CLEAN_NAME)
                expect(card).to_be_visible(timeout=30_000)

                card.get_by_role("button", name=say["preview"], exact=True).click()
                expect(card.get_by_role("heading", name="Piano della settimana")).to_be_visible(timeout=30_000)
                expect(card.get_by_text("lunedì: spesa")).to_be_visible()
                assert page.evaluate("() => [...document.scripts].some(s => s.textContent.includes('alert'))") is False
                overflow = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
                assert overflow <= 0, f"{overflow} px wider than the window"
                _shot(page, f"drafts-{language}-{size[0]}.png")

                # Save to computer: into Downloads, then again as "(1)".
                card.get_by_role("button", name=say["save"]).click()
                expect(card.get_by_role("status")).to_contain_text(say["saved"], timeout=30_000)
                card.get_by_role("button", name=say["save"]).click()
                expect(card.get_by_role("status")).to_contain_text("(1)", timeout=30_000)
                saved = {path.name for path in downloads.iterdir()}
                assert saved == {CLEAN_NAME, CLEAN_NAME.replace(".md", " (1).md")}, saved
                assert (downloads / CLEAN_NAME).read_text(encoding="utf-8") == CONTENT

                # Delete, asked in the app's own dialog; the saved copies stay.
                card.get_by_role("button", name=say["remove"]).click()
                ask = page.get_by_role("dialog", name=say["ask_remove"])
                ask.get_by_role("button", name=say["removeButton"], exact=True).click()
                expect(page.get_by_text(say["removed"])).to_be_visible(timeout=30_000)
                expect(page.get_by_text(say["none"])).to_be_visible()
                assert list((engine.data_dir / "drafts").rglob("*.md")) == []
                assert len(list(downloads.iterdir())) == 2
            finally:
                context.close()
                browser.close()

            assert errors == [] and dialogs == []

    wait_for(lambda: not pg_ctl_status(engine.data_dir) or None, 30, "Postgres to stop")
