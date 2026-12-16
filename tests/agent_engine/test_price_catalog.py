"""
@file tests/agent_engine/test_price_catalog.py
@description The providers' published prices from LiteLLM (roadmap point 8,
ADR-107): read once a day, kept whole on disk, used after the owner's own
price and before the estimate. Edge cases: offline, an error page, a cut or
oversized download, another shape, impossible numbers, a model of another
provider, a corrupt file on disk, updates turned off.
"""

from __future__ import annotations

import json
import os
import time

import httpx
import pytest

from app.llm_config import price_catalog, pricing


def _entry(provider: str, input_price: float = 1e-06, output_price: float = 2e-06, mode: str = "chat"):
    return {
        "litellm_provider": provider,
        "mode": mode,
        "input_cost_per_token": input_price,
        "output_cost_per_token": output_price,
    }


def _table(**extra):
    table = {f"filler-{index}": _entry("openai") for index in range(price_catalog.MIN_MODELS)}
    table.update(
        {
            "sample_spec": {"litellm_provider": "one of the providers", "input_cost_per_token": 0.0},
            "gpt-5.5": _entry("openai", 5e-06, 3e-05),
            "mistral/mistral-large-latest": _entry("mistral", 7e-07, 2.1e-06),
            "groq/openai/gpt-oss-120b": _entry("groq", 1.5e-07, 6e-07),
            "gemini/gemini-2.5-pro": _entry("gemini", 1.25e-06, 1e-05),
            "claude-sonnet-5-5": _entry("anthropic", 3e-06, 1.5e-05),
            # Not ÆHub's providers, not chat, not a price: left out.
            "bedrock/claude-sonnet-5-5": _entry("bedrock", 9e-06, 9e-05),
            "text-embedding-3-large": _entry("openai", 1.3e-07, 0, mode="embedding"),
            "gpt-free": _entry("openai", "free", None),
            "gpt-absurd": _entry("openai", 5.0, 5.0),
            "gpt-negative": _entry("openai", -1e-06, 1e-06),
            # A key without its provider's prefix is someone else's name.
            "mistral-medium": _entry("mistral"),
        }
    )
    table.update(extra)
    return table


def _serve(body, status: int = 200):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return httpx.MockTransport(lambda request: httpx.Response(status, content=raw))


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("AEHUB_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AEHUB_PRICE_UPDATES", "on")
    monkeypatch.delenv("AEHUB_PRICE_CATALOG_URL", raising=False)
    monkeypatch.setenv("AEHUB_MODEL_PRICES", "")
    monkeypatch.setenv(
        "AEHUB_MODEL_ROLES",
        json.dumps(
            {
                "architect": ["openai:gpt-5.5", "mistral:mistral-large-latest"],
                "research": ["groq:openai/gpt-oss-120b", "google:gemini-2.5-pro"],
                "fast_worker": ["openrouter:gpt-5.5-mini", "local:qwen3"],
                "critic": ["anthropic:claude-sonnet-5-5"],
            }
        ),
    )
    price_catalog.forget()
    yield
    price_catalog.forget()


def test_the_table_is_kept_per_provider_in_usd_per_million_tokens():
    status = price_catalog.refresh(_serve(_table()))
    assert status.state == "ok" and status.updated_at is not None
    assert price_catalog.price_of("openai", "gpt-5.5") == (5.0, 30.0)
    assert price_catalog.price_of("mistral", "mistral-large-latest") == (0.7, 2.1)
    assert price_catalog.price_of("groq", "openai/gpt-oss-120b") == (0.15, 0.6)
    assert price_catalog.price_of("google", "gemini-2.5-pro") == (1.25, 10.0)
    for provider, model in (
        ("openai", "text-embedding-3-large"),
        ("openai", "gpt-free"),
        ("openai", "gpt-absurd"),
        ("openai", "gpt-negative"),
        ("openai", "sample_spec"),
        ("mistral", "mistral-medium"),
        # Another provider's price is never borrowed.
        ("openrouter", "gpt-5.5"),
        ("local", "gpt-5.5"),
        ("openai", "claude-sonnet-5-5"),
    ):
        assert price_catalog.price_of(provider, model) is None, (provider, model)
    on_disk = json.loads(price_catalog.catalog_path().read_text(encoding="utf-8"))
    assert on_disk["source"] == price_catalog.SOURCE_URL


def test_the_owner_s_price_wins_then_litellm_then_the_estimate(monkeypatch):
    price_catalog.refresh(_serve(_table()))
    assert pricing.price_for("gpt-5.5") == (5.0, 30.0, False)
    assert pricing.price_source("gpt-5.5") == "litellm"
    monkeypatch.setenv("AEHUB_MODEL_PRICES", json.dumps({"gpt-5.5": {"input": 1, "output": 2}}))
    assert pricing.price_for("gpt-5.5") == (1.0, 2.0, False)
    assert pricing.price_source("gpt-5.5") == "manual"
    # No price anywhere: the estimate, flagged; the source says unknown.
    assert pricing.price_for("gpt-5.5-mini")[2] is True
    assert pricing.price_source("gpt-5.5-mini") is None
    assert pricing.price_source("qwen3") is None
    assert pricing.price_source("chatgpt:gpt-5.5") == "plan"
    # The cost of a call uses it.
    cost, estimated = pricing.compute_cost("mistral-large-latest", 1_000_000, 1_000_000)
    assert (cost, estimated) == (2.8, False)


@pytest.mark.parametrize(
    ("transport", "state"),
    [
        (httpx.MockTransport(lambda request: (_ for _ in ()).throw(httpx.ConnectError("down"))), "offline"),
        (_serve(b"<html>rate limited</html>", status=429), "offline"),
        (_serve(b"<html>not json</html>"), "unexpected"),
        (_serve(json.dumps(_table()).encode()[: len(json.dumps(_table())) // 2]), "unexpected"),
        (_serve([1, 2, 3]), "unexpected"),
        (_serve({"gpt-5.5": _entry("openai")}), "unexpected"),
    ],
    ids=["offline", "error-page", "not-json", "cut", "a-list", "too-few"],
)
def test_a_bad_download_keeps_the_last_good_copy(transport, state):
    price_catalog.refresh(_serve(_table()))
    before = price_catalog.catalog_path().read_bytes()
    status = price_catalog.refresh(transport)
    assert status.state == state
    assert price_catalog.catalog_path().read_bytes() == before
    assert price_catalog.price_of("openai", "gpt-5.5") == (5.0, 30.0)
    assert status.models > 0
    # No temporary file left behind.
    assert [path.name for path in price_catalog.catalog_path().parent.iterdir()] == [price_catalog.FILE_NAME]


def test_a_download_larger_than_the_table_can_be_is_refused(monkeypatch):
    monkeypatch.setattr(price_catalog, "SIZE_LIMIT", 1000)
    assert price_catalog.refresh(_serve(_table())).state == "unexpected"
    assert not price_catalog.catalog_path().exists()
    assert price_catalog.price_of("openai", "gpt-5.5") is None


def test_a_corrupt_file_on_disk_prices_nothing_and_a_download_mends_it():
    path = price_catalog.catalog_path()
    path.write_text("{half a file", encoding="utf-8")
    assert price_catalog.price_of("openai", "gpt-5.5") is None
    assert price_catalog.status().state == "never"
    assert price_catalog.refresh_if_stale(_serve(_table())).state == "ok"
    assert price_catalog.price_of("openai", "gpt-5.5") == (5.0, 30.0)


def test_a_copy_replaced_within_the_same_clock_tick_is_read_again():
    # Windows: a file replaced at once can keep the time it had; its size
    # still tells, and what ÆHub writes itself is used without reading back.
    path = price_catalog.catalog_path()
    path.write_text("{half a file", encoding="utf-8")
    tick = path.stat().st_mtime_ns
    assert price_catalog.price_of("openai", "gpt-5.5") is None
    assert price_catalog.refresh(_serve(_table())).state == "ok"
    os.utime(path, ns=(tick, tick))
    assert price_catalog.price_of("openai", "gpt-5.5") == (5.0, 30.0)

    body = json.loads(path.read_text(encoding="utf-8"))
    body["prices"]["openai:gpt-5.5"] = [1.25, 10.0]
    path.write_text(json.dumps(body), encoding="utf-8")
    os.utime(path, ns=(tick, tick))
    assert price_catalog.price_of("openai", "gpt-5.5") == (1.25, 10.0)


def test_a_day_passes_between_downloads(monkeypatch):
    calls = []

    def answer(request):
        calls.append(str(request.url))
        return httpx.Response(200, content=json.dumps(_table()).encode())

    transport = httpx.MockTransport(answer)
    price_catalog.refresh_if_stale(transport)
    price_catalog.refresh_if_stale(transport)
    assert len(calls) == 1
    old = time.time() - price_catalog.MAX_AGE_SECONDS - 60
    data = json.loads(price_catalog.catalog_path().read_text(encoding="utf-8"))
    data["updated_at"] = old
    price_catalog.catalog_path().write_text(json.dumps(data), encoding="utf-8")
    os.utime(price_catalog.catalog_path(), (old, old))
    price_catalog.refresh_if_stale(transport)
    assert len(calls) == 2


def test_a_mirror_is_read_instead_when_set(monkeypatch):
    seen = []
    monkeypatch.setenv("AEHUB_PRICE_CATALOG_URL", "https://mirror.example/prices.json")

    def answer(request):
        seen.append(str(request.url))
        return httpx.Response(200, content=json.dumps(_table()).encode())

    assert price_catalog.refresh(httpx.MockTransport(answer)).source_url == "https://mirror.example/prices.json"
    assert seen == ["https://mirror.example/prices.json"]


def test_off_downloads_nothing_and_the_copy_still_prices(monkeypatch):
    price_catalog.refresh(_serve(_table()))
    monkeypatch.setenv("AEHUB_PRICE_UPDATES", "off")
    never = httpx.MockTransport(lambda request: pytest.fail("Downloaded while off."))
    assert price_catalog.refresh(never).state == "off"
    assert price_catalog.refresh_if_stale(never).state == "off"
    assert price_catalog.price_of("openai", "gpt-5.5") == (5.0, 30.0)


def test_the_settings_say_which_price_is_used_and_stop_warning_for_published_ones(monkeypatch):
    from app.core.settings_service import check_configuration, routed_models

    def missing():
        issue = next((issue for issue in check_configuration() if issue.code == "price_missing"), None)
        return set(issue.params["models"].split(", ")) if issue else set()

    assert {"gpt-5.5", "mistral-large-latest"} <= missing()
    price_catalog.refresh(_serve(_table()))
    assert missing() == {"gpt-5.5-mini", "qwen3"}

    models = {entry["model"]: entry for entry in routed_models()}
    assert models["gpt-5.5"]["price"] == {"input": 5.0, "output": 30.0, "source": "litellm"}
    assert models["gpt-5.5-mini"]["price"] == {"input": None, "output": None, "source": None}
    monkeypatch.setenv("AEHUB_MODEL_PRICES", json.dumps({"qwen3": {"input": 0, "output": 0}}))
    assert {entry["model"]: entry for entry in routed_models()}["qwen3"]["price"] == {
        "input": 0.0,
        "output": 0.0,
        "source": "manual",
    }
