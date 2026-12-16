"""
@file tests/security/test_browser_extract.py
@description The browser tool's own steps with a fake Playwright (ADR-061):
the pinned proxy and the request guards are always set, the browser is always
closed, the page becomes readable text, and every failure becomes the tool's
answer. The tests with real Chromium are in `test_browser_ssrf.py` (CI).
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any, Dict, List

import pytest

from app.core import pinned_proxy
from app.core.ssrf_protector import SSRFError, SSRFProtector
from app.skills import browser_skill

PAGE = """
<html><head><style>body{color:red}</style><script>steal()</script></head>
<body><nav>Menu</nav><h1>Weather in Milan</h1><p>Sunny, 21 degrees.</p>
<iframe src="x"></iframe><noscript>enable js</noscript><footer>Cookies</footer></body></html>
"""


class FakeProxy:
    url = "http://127.0.0.1:40123"
    opened = 0
    closed = 0

    async def __aenter__(self):
        FakeProxy.opened += 1
        return self

    async def __aexit__(self, *exc):
        FakeProxy.closed += 1
        return False


class FakeBrowser:
    def __init__(self, record: Dict[str, Any]) -> None:
        self.record = record

    async def new_context(self, **kwargs):
        self.record["context"] = kwargs
        return FakeContext(self.record)

    async def close(self):
        self.record["browser_closed"] = True


class FakeContext:
    def __init__(self, record: Dict[str, Any]) -> None:
        self.record = record

    async def route(self, pattern, handler):
        self.record["route"] = handler

    async def route_web_socket(self, pattern, handler):
        self.record["web_socket"] = handler

    async def new_page(self):
        return FakePage(self.record)

    async def close(self):
        self.record["context_closed"] = True


class FakePage:
    def __init__(self, record: Dict[str, Any]) -> None:
        self.record = record

    async def goto(self, url, **kwargs):
        self.record["goto"] = (url, kwargs)
        if self.record.get("fail"):
            raise RuntimeError("net::ERR_NAME_NOT_RESOLVED")

    async def content(self):
        return self.record.get("html", PAGE)


def fake_playwright(record: Dict[str, Any]):
    class Chromium:
        async def launch(self, **kwargs):
            record["launch"] = kwargs
            return FakeBrowser(record)

    class Playwright:
        chromium = Chromium()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    return lambda: Playwright()


@pytest.fixture
def record(monkeypatch) -> Dict[str, Any]:
    pytest.importorskip("playwright.async_api")
    data: Dict[str, Any] = {}
    monkeypatch.setattr(
        SSRFProtector, "validate_url", staticmethod(lambda url: (None, "93.184.215.14"))
    )
    monkeypatch.setattr(pinned_proxy, "PinnedProxy", FakeProxy)
    monkeypatch.setattr("playwright.async_api.async_playwright", fake_playwright(data))
    return data


def test_the_page_becomes_text_through_the_pinned_proxy(record):
    text = asyncio.run(browser_skill.browse_and_extract("https://example.org/weather"))

    assert text == "Weather in Milan\nSunny, 21 degrees."
    assert record["launch"]["proxy"] == {"server": FakeProxy.url, "bypass": "<-loopback>"}
    assert record["context"] == {"service_workers": "block"}
    assert record["route"] is browser_skill.guard_request
    assert record["web_socket"] is browser_skill.guard_web_socket
    assert record["goto"][0] == "https://example.org/weather"
    assert record["context_closed"] and record["browser_closed"]


def test_a_long_page_is_cut_and_says_so(record):
    record["html"] = "<p>" + "word " * 5000 + "</p>"

    text = asyncio.run(browser_skill.browse_and_extract("https://example.org/long"))

    assert text.endswith("[Content truncated by browser skill]")
    assert len(text) < 10_100


def test_a_page_error_is_the_answer_and_the_browser_still_closes(record):
    record["fail"] = True

    text = asyncio.run(browser_skill.browse_and_extract("https://nowhere.invalid/"))

    assert text == "Browser Error: net::ERR_NAME_NOT_RESOLVED"
    assert record["context_closed"] and record["browser_closed"]


def test_a_refused_address_never_starts_the_browser(record, monkeypatch):
    def refuse(url):
        raise SSRFError("private address")

    monkeypatch.setattr(SSRFProtector, "validate_url", staticmethod(refuse))

    text = asyncio.run(browser_skill.browse_and_extract("http://10.0.0.1/admin"))

    assert text == "Browser Error: private address"
    assert "launch" not in record


def test_without_playwright_the_tool_says_so(monkeypatch):
    monkeypatch.setattr(
        SSRFProtector, "validate_url", staticmethod(lambda url: (None, "93.184.215.14"))
    )
    monkeypatch.setitem(sys.modules, "playwright.async_api", None)

    text = asyncio.run(browser_skill.browse_and_extract("https://example.org/"))

    assert text == "Browser Error: Playwright is not installed."


class FakeWebSocket:
    def __init__(self, url: str) -> None:
        self.url = url
        self.events: List[Any] = []

    def connect_to_server(self):
        self.events.append("connected")

    async def close(self, code: int, reason: str):
        self.events.append((code, reason))


def test_a_web_socket_reaches_only_a_public_address(monkeypatch):
    monkeypatch.setattr(SSRFProtector, "is_safe_ip", staticmethod(lambda ip: ip == "127.0.0.1"))

    public = FakeWebSocket("ws://127.0.0.1:9/live")
    asyncio.run(browser_skill.guard_web_socket(public))
    assert public.events == ["connected"]

    private = FakeWebSocket("wss://127.0.0.2:9/live")
    asyncio.run(browser_skill.guard_web_socket(private))
    assert private.events == [(1008, "Blocked by ÆHub")]
