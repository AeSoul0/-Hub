"""
@file tests/desktop/test_desktop_slash.py
@description Slash commands run with no model (roadmap point 13, ADR-113),
in the desktop app on the system it runs on: the real engine with its own
Postgres and **no model connected** (no role configured, no key), a home
folder with a space and non-ASCII letters (as C:\\Users\\Renée), and a real
Chromium on the static export, Italian on a narrow window and English on a
wide one.

- "/" opens the menu; it filters by name in both languages, the keys choose,
  Esc closes; the model commands are tagged and the menu says why the model
  may not answer;
- "/timer 10" and a reminder with non-ASCII words answer at once, marked
  instant, and the model is never called;
- an unknown command and wrong words are answered with the way to use them;
- "/nuova" ("/new") empties the conversation without sending anything;
- no grey browser dialog, no page error, nothing wider than the window.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_harness import (  # noqa: E402 - the folder is put on the path above
    AGENT_ON,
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

SHOTS = Path(os.environ.get("AEHUB_SCREENSHOTS", "")) if os.environ.get("AEHUB_SCREENSHOTS") else None

TEXT: Dict[str, Dict[str, str]] = {
    "it": {
        "command": "Comando",
        "send": "INVIA",
        "timer": "Timer di 10 minuti avviato.",
        "remind": "/ricordami alle 18 di chiamare Renée",
        "reminded": "Te lo ricordo alle 18:00.",
        "unknown": "Non conosco il comando /xyz. Scrivi /aiuto per vedere quelli che ci sono.",
        "usage": "Si usa così: /volume su, /volume giù, /volume muto o /volume 40.",
        "instant": "istantaneo",
        "uses": "usa il modello",
        "model": "Il modello potrebbe non rispondere ora:",
        "none": "Nessun comando inizia così",
        "new": "/nuova",
        "other": "/sea",
        "other_name": "/search",
    },
    "en": {
        "command": "Command",
        "send": "SEND",
        "timer": "Timer of 10 minutes started.",
        "remind": "/remind at 18 to call Renée",
        "reminded": "I'll remind you at 18:00.",
        "unknown": "I don't know the command /xyz. Type /help to see the ones there are.",
        "usage": "Use it like this: /volume up, /volume down, /volume mute or /volume 40.",
        "instant": "instant",
        "uses": "uses the model",
        "model": "The model may not answer now:",
        "none": "No command starts like this",
        "new": "/new",
        "other": "/cer",
        "other_name": "/cerca",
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
        page.screenshot(path=str(SHOTS / name), animations="disabled")


@pytest.mark.skipif(not AVAILABLE, reason=require_or_skip_reason())
@pytest.mark.skipif(not browser_ready(), reason=BROWSER_REASON)
@pytest.mark.parametrize(("language", "size"), [("it", (360, 800)), ("en", (1280, 900))], ids=["italian-narrow", "english"])
def test_slash_commands_run_with_no_model(tmp_path, language, size):
    from playwright.sync_api import expect, sync_playwright

    say = TEXT[language]
    home = tmp_path / "home di Renée Æ"
    home.mkdir(parents=True)

    with FakeModelServer() as model:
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

            try:
                page.goto(engine.launch_url)
                page.wait_for_url(f"{engine.origin}/control-plane**")
                # No model: no role, no key. Only the language is set.
                assert context.request.put(
                    f"{engine.origin}/api/settings", data={"values": {"AEHUB_UI_LANGUAGE": language}}
                ).ok
                state = context.request.get(f"{engine.origin}/api/instant/commands").json()
                assert state["model_problem"], "with no model configured the menu must say why"

                page.goto(f"{engine.origin}/")
                command = page.get_by_role("textbox", name=say["command"])
                expect(command).to_be_editable(timeout=30_000)

                # The menu: every command, the model ones tagged, the model's state.
                command.fill("/")
                menu = page.get_by_test_id("slash-menu")
                expect(menu).to_be_visible(timeout=30_000)
                expect(menu.get_by_role("option")).to_have_count(len(state["commands"]))
                expect(menu.get_by_text(say["uses"])).to_have_count(2)
                expect(menu.get_by_role("note")).to_contain_text(say["model"])
                overflow = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
                assert overflow <= 0, f"{overflow} px wider than the window"
                _shot(page, f"slash-{language}-{size[0]}.png")

                # The other language's name finds its command; Esc closes.
                command.fill(say["other"])
                expect(menu.get_by_role("option", name=say["other_name"])).to_be_visible()
                command.press("Escape")
                expect(menu).to_be_hidden()
                command.fill("/xy")
                expect(page.get_by_text(say["none"])).to_be_visible()

                # "/tim" + Tab fills the name; the number follows; the answer is instant.
                command.fill("/tim")
                command.press("Tab")
                expect(command).to_have_value("/timer ")
                command.press_sequentially("10")
                command.press("Enter")
                expect(page.get_by_text(say["timer"], exact=True)).to_be_visible(timeout=30_000)
                expect(page.get_by_text(say["instant"]).first).to_be_visible()

                command.fill(say["remind"])
                command.press("Enter")
                expect(page.get_by_text(say["reminded"], exact=True)).to_be_visible(timeout=30_000)

                command.fill("/xyz")
                command.press("Escape")
                command.press("Enter")
                expect(page.get_by_text(say["unknown"], exact=True)).to_be_visible(timeout=30_000)
                command.fill("/volume forte")
                command.press("Enter")
                expect(page.get_by_text(say["usage"], exact=True)).to_be_visible(timeout=30_000)

                # "/nuova" empties the conversation, sending nothing.
                command.fill(say["new"])
                command.press("Enter")
                expect(page.get_by_text(say["timer"], exact=True)).to_be_hidden(timeout=30_000)
                expect(command).to_have_value("")

                assert model.requests == [], "a slash command must not call a model"
            finally:
                context.close()
                browser.close()

            assert errors == [] and dialogs == []

    wait_for(lambda: not pg_ctl_status(engine.data_dir) or None, 30, "Postgres to stop")
