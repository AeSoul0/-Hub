"""
@file tests/desktop/test_desktop_mcp_page.py
@description The Connections card of the Tools page in the desktop app
(ADR-108), in a real browser over the static export, on the system it runs
on: every service of the catalog offers Connect as a plain button (amber is
for saving, ADR-108), the custom address takes https only, and the page
names no token. Italian on a narrow window, English on a wide one.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

import pytest
from desktop_browser import launch_page, screenshot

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

TEXT = {
    "it": {
        "connect": "Collega Notion",
        "address": "Indirizzo del server",
        "https": "Scrivi un indirizzo che inizia con https://.",
        "plain": "Collega",
    },
    "en": {
        "connect": "Connect Notion",
        "address": "Server address",
        "https": "Write an address that starts with https://.",
        "plain": "Connect",
    },
}

# The colour of a button that saves, as the page itself resolves it.
AMBER = """() => {
    const probe = document.createElement("span");
    probe.style.color = "var(--amber)";
    document.body.appendChild(probe);
    const colour = getComputedStyle(probe).color;
    probe.remove();
    return colour;
}"""


@pytest.mark.skipif(not AVAILABLE, reason=require_or_skip_reason())
@pytest.mark.skipif(not browser_ready(), reason=BROWSER_REASON)
@pytest.mark.parametrize(
    ("language", "size"), [("it", (360, 740)), ("en", (1280, 860))], ids=["italian-narrow", "english"]
)
def test_the_connections_card_offers_plain_connect_buttons(tmp_path, language, size):
    from playwright.sync_api import expect, sync_playwright

    say = TEXT[language]
    with FakeModelServer() as model:
        engine = Engine(tmp_path, model, EXPORT)

        with running_engine(engine), sync_playwright() as playwright:
            errors: List[str] = []
            browser, context, page = launch_page(playwright, language, size, errors)
            try:
                page.goto(engine.launch_url)
                page.wait_for_url(f"{engine.origin}/control-plane**")
                language_set = context.request.put(
                    f"{engine.origin}/api/settings", data={"values": {"AEHUB_UI_LANGUAGE": language}}
                )
                assert language_set.ok, language_set.text()

                page.goto(f"{engine.origin}/control-plane/tools/")
                connect = page.get_by_role("button", name=say["connect"], exact=True)
                expect(connect).to_be_visible(timeout=30_000)
                amber = page.evaluate(AMBER)
                assert connect.evaluate("button => getComputedStyle(button).color") != amber
                assert connect.evaluate("button => getComputedStyle(button).borderTopColor") != amber

                # A custom address: https only, and its Connect is plain too.
                address = page.get_by_label(say["address"])
                address.scroll_into_view_if_needed()
                address.fill("http://mcp.example.com/mcp")
                expect(page.get_by_text(say["https"])).to_be_visible()
                plain = page.get_by_role("button", name=say["plain"], exact=True)
                expect(plain).to_be_disabled()
                address.fill("https://mcp.example.com/mcp")
                expect(plain).to_be_enabled()
                assert plain.evaluate("button => getComputedStyle(button).color") != amber
                # The card that holds the address field: the Connections card.
                card = address.locator("xpath=ancestor::*[self::section or self::div][.//h2 or .//h3][1]")
                screenshot(card, f"connections-{language}-{size[0]}.png")

                # Nothing on the page reads like a token.
                body = page.content().lower()
                assert "access_token" not in body and "refresh_token" not in body
            finally:
                context.close()
                browser.close()

            assert errors == []

    wait_for(lambda: not pg_ctl_status(engine.data_dir) or None, 30, "Postgres to stop")
