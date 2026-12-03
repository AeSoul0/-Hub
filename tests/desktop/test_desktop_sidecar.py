"""
@file tests/desktop/test_desktop_sidecar.py
@description M14 exit test (ADR-020): the desktop sidecar, end to end.

The real `backend/desktop.py`, as the Tauri shell starts it, from an empty
data folder:

1. it creates and starts its own Postgres + pgvector cluster and the API on
   free loopback ports, and announces the launch URL on stdout;
2. the launch token opens a session once; the static frontend is served from
   the same origin; foreign Host names and cross-origin writes are refused;
3. onboarding through the HTTP API: a provider key into the keyring
   (a file-backed fake here), models, prices, budget;
4. the first run proposes a HIGH-risk call, which waits for approval; once
   approved the run completes;
5. closing stdin stops the API and Postgres.

Only the model is fake: an OpenAI-compatible server in this process, used
through the "local" provider. Needs PostgreSQL with pgvector
(AEHUB_TEST_PG_BIN or initdb on PATH); skipped otherwise.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from types import SimpleNamespace
import queue
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Self

import httpx
import pytest


BACKEND = Path(__file__).resolve().parents[2] / "backend"
WORKER = "desk-worker"
CRITIC = "desk-critic"
STARTUP_SECONDS = 180


def _pg_bin() -> Optional[Path]:
    sys.path.insert(0, str(BACKEND))
    from app.desktop.postgres import PostgresError, find_bin_dir

    try:
        return find_bin_dir(os.getenv("AEHUB_TEST_PG_BIN"))
    except PostgresError:
        return None


def _has_pgvector(bin_dir: Path) -> bool:
    pg_config = bin_dir / ("pg_config.exe" if sys.platform == "win32" else "pg_config")
    candidates = [bin_dir.parent / "share" / "extension"]

    if pg_config.is_file():
        share = subprocess.run([str(pg_config), "--sharedir"], capture_output=True, text=True, check=False).stdout.strip()
        if share:
            candidates.append(Path(share) / "extension")

    return any((folder / "vector.control").is_file() for folder in candidates)


PG_BIN = _pg_bin()
AVAILABLE = PG_BIN is not None and _has_pgvector(PG_BIN)

# CI sets AEHUB_REQUIRE_DESKTOP_TEST=1: there a missing pgvector is a broken
# setup, not a reason to skip the exit test.
if not AVAILABLE and os.getenv("AEHUB_REQUIRE_DESKTOP_TEST") == "1":
    raise RuntimeError(f"PostgreSQL with pgvector is required here (found binaries: {PG_BIN}).")

pytestmark = pytest.mark.skipif(
    not AVAILABLE,
    reason="PostgreSQL with pgvector not found (set AEHUB_TEST_PG_BIN)",
)


# ==============================================================================
# FAKE MODEL AND KEYRING
# ==============================================================================


class FakeModelServer:
    """
    OpenAI-compatible Chat Completions. The Worker asks for a shell command
    until it sees the tool's result, then answers; the Critic accepts.
    """

    def __init__(self) -> None:
        self.requests: List[Dict[str, Any]] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def do_POST(self) -> None:  # noqa: N802 - http.server API
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append(body)
                reply = json.dumps(owner.answer(body)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def answer(self, body: Dict[str, Any]) -> Dict[str, Any]:
        message: Dict[str, Any] = {"role": "assistant", "content": None}

        if body["model"] == CRITIC:
            message["content"] = json.dumps({"decision": "ACCEPT", "issues": []})
        elif any(item.get("role") == "tool" for item in body["messages"]):
            message["content"] = "The command ran after your approval."
        else:
            message["tool_calls"] = [
                {
                    "id": "call_shell_1",
                    "type": "function",
                    "function": {
                        "name": "execute_shell_script",
                        "arguments": json.dumps({"command": "echo hello"}),
                    },
                }
            ]

        return {
            "id": f"chatcmpl-{len(self.requests)}",
            "object": "chat.completion",
            "created": 0,
            "model": body["model"],
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        }

    def __enter__(self) -> Self:
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()


FAKE_LAUNCHER = '''
import json
from pathlib import Path

STORE = Path(__file__).with_name("keyring.json")
SECRETS = {
    "AEHUB_SECRET_KEY": "login key",
    "OPENAI_API_KEY": "OpenAI",
    "OPENROUTER_API_KEY": "OpenRouter",
    "GROQ_API_KEY": "Groq",
}


class FileStore:
    name = "test file store"

    def _load(self):
        return json.loads(STORE.read_text()) if STORE.exists() else {}

    def get(self, key):
        return self._load().get(key)

    def set(self, key, value):
        values = self._load()
        values[key] = value
        STORE.write_text(json.dumps(values))


def open_store():
    return FileStore()


def ensure_login_key(store):
    if not store.get("AEHUB_SECRET_KEY"):
        store.set("AEHUB_SECRET_KEY", "desktop-test-login-key")
'''


# ==============================================================================
# SIDECAR PROCESS
# ==============================================================================


def _sidecar_env(tmp_path: Path, model_url: str) -> Dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("AEHUB_", "OPENAI_", "OPENROUTER_", "GROQ_", "POSTGRES_", "REDIS_"))
    }
    env.update(
        {
            "AEHUB_LAUNCHER": str(tmp_path / "launcher" / "aehub_launcher.py"),
            "AEHUB_LOCAL_BASE_URL": model_url,
            "AEHUB_ALLOWED_DIRS": str(tmp_path / "workspace"),
            "AEHUB_EMBEDDER": "hash",
            # No speech model downloads in a test run.
            "AEHUB_VOICE": "off",
            # The first run goes through the Critic too (a simple answer would skip it).
            "AEHUB_CRITIC_SIMPLE": "check",
            "AEHUB_TELEMETRY_CONSOLE": "0",
            "PYTHONUNBUFFERED": "1",
        }
    )
    return env


def _read_line(stream, timeout: float) -> Dict[str, Any]:
    lines: "queue.Queue[str]" = queue.Queue()
    threading.Thread(target=lambda: lines.put(stream.readline()), daemon=True).start()

    try:
        line = lines.get(timeout=timeout)
    except queue.Empty:
        raise AssertionError("The sidecar did not announce itself in time.") from None

    assert line, "The sidecar exited before announcing itself."
    return json.loads(line)


def _wait(predicate, timeout: float, what: str):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.5)

    raise AssertionError(f"Timed out waiting for {what}.")


@contextmanager
def running_sidecar(tmp_path: Path, frontend: Path):
    """
    The real sidecar from an empty data folder, the fake model behind it.
    On exit stdin is closed, as the window does; `app.process` is then done.
    """
    (tmp_path / "launcher").mkdir()
    (tmp_path / "launcher" / "aehub_launcher.py").write_text(FAKE_LAUNCHER, encoding="utf-8")
    data_dir = tmp_path / "data"
    stderr_log = tmp_path / "sidecar.log"

    with FakeModelServer() as model, open(stderr_log, "w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [
                sys.executable,
                str(BACKEND / "desktop.py"),
                "--data-dir", str(data_dir),
                "--pg-bin", str(PG_BIN),
                "--frontend-dir", str(frontend),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            text=True,
            env=_sidecar_env(tmp_path, model.base_url),
        )
        app = SimpleNamespace(process=process, model=model, log=stderr_log, data_dir=data_dir)

        try:
            ready = _read_line(process.stdout, STARTUP_SECONDS)
            assert ready["event"] == "ready", (ready, stderr_log.read_text(encoding="utf-8")[-4000:])
            app.ready = ready
            app.launch_url = ready["url"]
            app.origin = f"http://127.0.0.1:{ready['port']}"
            yield app
        finally:
            # Closing stdin stops everything.
            if process.stdin:
                process.stdin.close()
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
            finally:
                if process.stdout:
                    process.stdout.close()


def configure_models(put, post) -> None:
    """
    Onboarding as the setup page sends it: local models, prices, budget.
    """
    roles = {role: [f"local:{WORKER}"] for role in ("architect", "research", "fast_worker", "triage")}
    roles["critic"] = [f"local:{CRITIC}"]
    configured = put(
        "/api/settings",
        {
            "values": {
                "AEHUB_MODEL_ROLES": json.dumps(roles),
                "AEHUB_MODEL_PRICES": json.dumps(
                    {WORKER: {"input": 1.0, "output": 2.0}, CRITIC: {"input": 0.5, "output": 1.0}}
                ),
                "AEHUB_MONTHLY_BUDGET": "5",
                "AEHUB_RUN_MAX_COST": "1",
            }
        },
    )
    assert configured["ready"] is True, configured["issues"]
    assert post("/api/settings/onboarding")["onboarding"]["completed"] is True


def _postgres_stopped(data_dir: Path) -> bool:
    status = subprocess.run(
        [str(PG_BIN / ("pg_ctl.exe" if sys.platform == "win32" else "pg_ctl")), "status", "-D", str(data_dir / "pgdata")],
        check=False,
        capture_output=True,
        text=True,
    )
    return status.returncode != 0


def _finished(client: httpx.Client, run_id: str):
    detail = client.get(f"/api/runs/{run_id}").json()
    return detail if detail["status"] in ("completed", "failed") else None


def test_install_to_first_approved_run(tmp_path):
    frontend = tmp_path / "out"
    frontend.mkdir()
    (frontend / "index.html").write_text("<!doctype html><title>ÆHub</title><p>desktop</p>", encoding="utf-8")

    with running_sidecar(tmp_path, frontend) as app:
        origin, launch_url, model = app.origin, app.launch_url, app.model
        assert app.ready["frontend"] is True
        assert launch_url.startswith(f"{origin}/desktop/launch/")

        # The database password was generated into the keyring.
        keyring = json.loads((tmp_path / "launcher" / "keyring.json").read_text())
        assert len(keyring["AEHUB_DESKTOP_DB_PASSWORD"]) >= 32

        # --- 2. launch token, same origin, loopback hardening ----------
        with httpx.Client(base_url=origin, timeout=60) as anonymous:
            assert anonymous.get("/api/settings").status_code == 401
            assert anonymous.get("/health", headers={"Host": "evil.example"}).status_code == 400

        client = httpx.Client(base_url=origin, timeout=120)
        opened = client.get(launch_url, follow_redirects=False)
        assert opened.status_code == 303
        assert "aehub_session_token" in client.cookies

        with httpx.Client(base_url=origin, timeout=60) as stranger:
            assert stranger.get(launch_url, follow_redirects=False).status_code == 403

        page = client.get("/")
        assert page.status_code == 200 and "desktop" in page.text
        assert "'unsafe-inline'" in page.headers["content-security-policy"]

        assert client.get("/api/desktop").json() == {"desktop": True, "keyring": True}
        foreign = client.put(
            "/api/desktop/secrets",
            json={"OPENROUTER_API_KEY": "sk-or-x"},
            headers={"Origin": "http://localhost:9999"},
        )
        assert foreign.status_code == 403

        # --- 3. onboarding ----------------------------------------------
        saved = client.put(
            "/api/desktop/secrets",
            json={"OPENROUTER_API_KEY": "sk-or-desktop-test"},
            headers={"Origin": origin},
        )
        assert saved.status_code == 200, saved.text
        keyring = json.loads((tmp_path / "launcher" / "keyring.json").read_text())
        assert keyring["OPENROUTER_API_KEY"] == "sk-or-desktop-test"

        configure_models(
            lambda path, body: client.put(path, json=body).json(),
            lambda path: client.post(path).json(),
        )

        # --- 4. first run: HIGH call waits for the owner -----------------
        asked = client.post(
            "/api/orchestrator/ask",
            data={"text": "Run echo hello in the sandbox shell."},
        )
        assert asked.status_code == 200, asked.text

        pending = _wait(lambda: client.get("/api/approvals").json(), 60, "the approval request")
        assert len(pending) == 1
        approval = pending[0]
        assert approval["tool"] == "execute_shell_script"
        run_id = approval["run_id"]
        assert client.get(f"/api/runs/{run_id}").json()["status"] == "waiting_approval"

        decided = client.post(f"/api/approvals/{approval['id']}", json={"decision": "allow"})
        assert decided.status_code == 200, decided.text

        run = _wait(lambda: _finished(client, run_id), 120, "the run to finish")
        assert run["status"] == "completed", run
        assert {request["model"] for request in model.requests} == {WORKER, CRITIC}
        client.close()

    # --- 5. closing stdin stops everything -------------------------------
    assert app.process.returncode == 0, app.log.read_text(encoding="utf-8")[-4000:]
    assert _postgres_stopped(app.data_dir), "Postgres is still running after the sidecar stopped."


# ==============================================================================
# BROWSER SMOKE (M11 leftover, done in M15)
# ==============================================================================


EXPORT = BACKEND.parent / "frontend" / "out"


@pytest.mark.skipif(
    os.getenv("AEHUB_BROWSER_SMOKE") != "1" or not (EXPORT / "index.html").is_file(),
    reason="browser smoke: AEHUB_BROWSER_SMOKE=1, the static export and Playwright's Chromium",
)
def test_browser_smoke(tmp_path):
    """
    What a person does on first start, in a real Chromium: the launch URL
    logs in, a command typed in the Nucleo starts a run, its events show up
    live, the HIGH call is allowed from the Nucleo, the run shows as
    completed. No page script is blocked by the CSP.
    """
    from playwright.sync_api import expect, sync_playwright

    with running_sidecar(tmp_path, EXPORT) as app, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        console_errors: List[str] = []
        page.on("console", lambda message: message.type == "error" and console_errors.append(message.text))

        try:
            # 1. The launch URL opens the Control Plane, logged in.
            page.goto(app.launch_url)
            page.wait_for_url(f"{app.origin}/control-plane**")
            expect(page.get_by_text("APPROVALS").first).to_be_visible()

            # 2. Models and budget, as the setup page saves them.
            configure_models(
                lambda path, body: context.request.put(f"{app.origin}{path}", data=body).json(),
                lambda path: context.request.post(f"{app.origin}{path}").json(),
            )

            # 3. A typed command in the Nucleo, the home page (F1), once its
            # live stream is open.
            page.goto(f"{app.origin}/")
            expect(page.get_by_text("online", exact=True)).to_be_visible(timeout=30_000)
            command = page.get_by_role("textbox", name="Command")
            command.fill("Run echo hello in the sandbox shell.")
            # The run parks on the approval before the request returns.
            with page.expect_response("**/api/orchestrator/ask", timeout=120_000) as asked:
                command.press("Enter")
            assert asked.value.ok, asked.value.text()

            # 4. The engine's events arrive live; the HIGH call waits in the
            # Nucleo and the owner allows it there.
            expect(page.get_by_text("tool.approval_required").first).to_be_visible(timeout=60_000)
            allow = page.get_by_role("button", name="Allow", exact=True)
            expect(allow).to_be_visible(timeout=60_000)
            expect(page.get_by_text("execute_shell_script").first).to_be_visible()
            allow.click()
            expect(allow).to_be_hidden(timeout=60_000)

            # 5. The run completes.
            page.goto(f"{app.origin}/control-plane/runs/")
            expect(page.get_by_role("cell", name="completed").first).to_be_visible(timeout=120_000)

            blocked = [text for text in console_errors if "Content Security Policy" in text]
            assert blocked == [], blocked
        finally:
            context.close()
            browser.close()

    assert app.process.returncode == 0, app.log.read_text(encoding="utf-8")[-4000:]


# Every page of the interface, in the order of the Control Plane menu.
PAGES = [
    "/",
    "/control-plane/",
    "/control-plane/approvals/",
    "/control-plane/runs/",
    None,  # the view of the run made by the test
    "/control-plane/memory/",
    "/control-plane/documents/",
    "/control-plane/home/",
    "/control-plane/tools/",
    "/control-plane/skills/",
    "/control-plane/security/",
    "/control-plane/voice/",
    "/control-plane/settings/",
    "/control-plane/setup/",
    "/control-plane/system/",
]

# The page's width, the screen's, and the outermost elements that stick out
# on the right (tag, class, start of the text), to say what to fix.
WIDE_ELEMENTS = """
() => {
  const screen = window.innerWidth;
  const out = (el) => el.getBoundingClientRect().right > screen + 1;
  const wide = [...document.querySelectorAll('body *')]
    .filter((el) => out(el) && !(el.parentElement && out(el.parentElement)))
    .slice(0, 5)
    .map((el) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 30)} "${(el.innerText || '').trim().slice(0, 40)}"`);
  return [document.documentElement.scrollWidth, screen, wide];
}
"""

# The model lists of the providers answer 503 without a key or a network:
# the page then asks for the name by hand.
EXPECTED_FAILURES = ("/api/settings/provider-models/",)


@pytest.mark.skipif(
    os.getenv("AEHUB_BROWSER_SMOKE") != "1" or not (EXPORT / "index.html").is_file(),
    reason="browser smoke: AEHUB_BROWSER_SMOKE=1, the static export and Playwright's Chromium",
)
def test_browser_smoke_every_page_fits(tmp_path):
    """
    Every page, after a real run, on a desktop and on a phone (375 px): no
    horizontal scroll, no script error, no refused request. The first pass
    by hand (2026-11-25) found the Nucleo's command bar wider than a phone
    and the general rate limit refusing the owner after about ten pages.
    """
    from playwright.sync_api import expect, sync_playwright

    problems: List[str] = []

    with running_sidecar(tmp_path, EXPORT) as app, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        page = context.new_page()

        try:
            page.goto(app.launch_url)
            page.wait_for_url(f"{app.origin}/control-plane**")
            configure_models(
                lambda path, body: context.request.put(f"{app.origin}{path}", data=body).json(),
                lambda path: context.request.post(f"{app.origin}{path}").json(),
            )

            page.goto(f"{app.origin}/")
            expect(page.get_by_text("online", exact=True)).to_be_visible(timeout=30_000)
            command = page.get_by_role("textbox", name="Command")
            command.fill("Run echo hello in the sandbox shell.")
            with page.expect_response("**/api/orchestrator/ask", timeout=120_000):
                command.press("Enter")
            allow = page.get_by_role("button", name="Allow", exact=True)
            expect(allow).to_be_visible(timeout=60_000)
            allow.click()
            expect(allow).to_be_hidden(timeout=60_000)
            run_id = context.request.get(f"{app.origin}/api/runs").json()["runs"][0]["run_id"]
            page.close()

            for width, height in ((1280, 860), (375, 812)):
                sized = browser.new_context(
                    viewport={"width": width, "height": height},
                    storage_state=context.storage_state(),
                )

                for path in PAGES:
                    path = path or f"/control-plane/runs/view/?id={run_id}"
                    view = sized.new_page()
                    seen: List[str] = []
                    view.on("pageerror", lambda error, seen=seen: seen.append(f"script error: {error}"))
                    view.on(
                        "response",
                        lambda response, seen=seen: response.status >= 400
                        and not any(part in response.url for part in EXPECTED_FAILURES)
                        and seen.append(f"{response.status} {response.url.replace(app.origin, '')}"),
                    )
                    view.goto(f"{app.origin}{path}")
                    view.wait_for_load_state("networkidle")
                    view.wait_for_timeout(500)

                    scroll, inner, wide = view.evaluate(WIDE_ELEMENTS)
                    if scroll > inner:
                        seen.append(f"{scroll} px wide on a {inner} px screen: {wide}")

                    problems.extend(f"{path} at {width} px: {item}" for item in seen)
                    view.close()

                sized.close()
        finally:
            context.close()
            browser.close()

    assert problems == [], "\n".join(problems)



DOCUMENT = b"# Field notes\n\nThe zebra gate code is 4417. It opens the north paddock.\n"


@pytest.mark.skipif(
    os.getenv("AEHUB_BROWSER_SMOKE") != "1" or not (EXPORT / "index.html").is_file(),
    reason="browser smoke: AEHUB_BROWSER_SMOKE=1, the static export and Playwright's Chromium",
)
def test_browser_smoke_daily_use(tmp_path):
    """
    A day of use from the pages, end to end (Z2): the three steps of the
    first start, a memory added, a document uploaded and found, a command
    allowed from the Nucleo and its answer, the conversation in the history,
    STOP EVERYTHING on a waiting run and the engine resumed, the two runs on
    the RUN page. Only the role chains and prices are written through the
    API, because the setup's default model always uses the "openai" provider.
    """
    from playwright.sync_api import expect, sync_playwright

    with running_sidecar(tmp_path, EXPORT) as app, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        script_errors: List[str] = []
        page.on("pageerror", lambda error: script_errors.append(str(error)))

        def put_settings(values: Dict[str, str]) -> Dict[str, Any]:
            return context.request.put(f"{app.origin}/api/settings", data={"values": values}).json()

        def send(command_text: str) -> None:
            command = page.get_by_role("textbox", name="Command")
            command.fill(command_text)
            with page.expect_response("**/api/orchestrator/ask", timeout=120_000) as asked:
                command.press("Enter")
            assert asked.value.ok, asked.value.text()

        try:
            # 1. First start: the launch URL opens the setup, three steps.
            page.goto(app.launch_url)
            page.wait_for_url(f"{app.origin}/control-plane/setup**")
            expect(page.get_by_role("heading", name="FIRST START")).to_be_visible()
            roles = {r: [f"local:{WORKER}"] for r in ("architect", "research", "fast_worker", "triage")}
            roles["critic"] = [f"local:{CRITIC}"]
            put_settings(
                {
                    "AEHUB_MODEL_ROLES": json.dumps(roles),
                    "AEHUB_MODEL_PRICES": json.dumps(
                        {WORKER: {"input": 1.0, "output": 2.0}, CRITIC: {"input": 0.5, "output": 1.0}}
                    ),
                }
            )
            page.get_by_role("button", name="Check again").click()
            page.get_by_role("button", name="Continue", exact=True).click()
            expect(page.get_by_role("button", name="2. Folders")).to_have_attribute("aria-current", "step")
            page.get_by_role("button", name="Continue", exact=True).click()
            finish = page.get_by_role("button", name="Finish the first start")
            expect(finish).to_be_enabled(timeout=30_000)
            finish.click()
            expect(page.get_by_text("FIRST START DONE")).to_be_visible()

            # 2. A rule for every next run, written by the owner.
            page.goto(f"{app.origin}/control-plane/memory/")
            add = page.get_by_role("form", name="Add a memory")
            add.get_by_label("Kind").select_option("rule")
            add.get_by_label("Text").fill("Answer in one short sentence.")
            add.get_by_role("button", name="Save").click()
            expect(page.get_by_text("Rule saved")).to_be_visible()
            memories = page.get_by_role("region", name="Memories")
            expect(memories.get_by_role("heading", name="Memories 1")).to_be_visible()
            expect(memories.get_by_text("Answer in one short sentence.")).to_be_visible()

            # 3. A document uploaded, indexed and found.
            page.goto(f"{app.origin}/control-plane/documents/")
            upload = page.get_by_role("form", name="Upload a document")
            upload.locator("input[type=file]").set_input_files(
                files=[{"name": "field-notes.md", "mimeType": "text/markdown", "buffer": DOCUMENT}]
            )
            upload.get_by_role("button", name="Upload").click()
            expect(page.get_by_text("field-notes.md uploaded")).to_be_visible(timeout=30_000)
            search = page.get_by_role("region", name="Search the documents")
            search.get_by_role("searchbox").fill("zebra gate code")
            search.get_by_role("button", name="Search").click()
            expect(search.get_by_text("4417").first).to_be_visible(timeout=30_000)

            # 4. A command from the Nucleo, allowed there, and its answer.
            page.goto(f"{app.origin}/")
            expect(page.get_by_text("online", exact=True)).to_be_visible(timeout=30_000)
            send("Run echo hello in the sandbox shell.")
            allow = page.get_by_role("button", name="Allow", exact=True)
            expect(allow).to_be_visible(timeout=60_000)
            allow.click()
            expect(allow).to_be_hidden(timeout=60_000)
            conversation = page.get_by_role("complementary", name="Conversation")
            expect(conversation.get_by_text("The command ran after your approval.").first).to_be_visible(
                timeout=120_000
            )

            # 5. The conversation is in the history.
            conversation.get_by_role("button", name="HISTORY").click()
            expect(conversation.get_by_text("Run echo hello in the sandbox shell.").first).to_be_visible(
                timeout=30_000
            )
            conversation.get_by_role("group", name="Conversation view").get_by_role("button").first.click()

            # 6. STOP EVERYTHING on a run waiting for approval, then resume.
            send("Run echo bye in the sandbox shell.")
            expect(allow).to_be_visible(timeout=60_000)
            page.get_by_role("button", name="STOP EVERYTHING", exact=True).click()
            page.get_by_role("button", name="SURE? STOP EVERYTHING").click()
            resume = page.get_by_role("button", name="ENGINE STOPPED · RESUME")
            expect(resume).to_be_visible(timeout=30_000)
            runs = _wait(
                lambda: (
                    listed
                    if len(listed := context.request.get(f"{app.origin}/api/runs").json()["runs"]) >= 2
                    and all(run["status"] not in ("running", "waiting_approval") for run in listed)
                    else None
                ),
                60,
                "both runs to have stopped",
            )
            assert sorted(run["status"] for run in runs) == ["cancelled", "completed"], runs
            resume.click()
            expect(resume).to_be_hidden(timeout=30_000)
            expect(page.get_by_text("online", exact=True)).to_be_visible(timeout=30_000)

            # 7. Both runs on the RUN page, with their outcome.
            page.goto(f"{app.origin}/control-plane/runs/")
            history = page.get_by_role("table")
            expect(
                history.get_by_role("row").filter(has_text="Run echo hello").filter(has_text="completed")
            ).to_be_visible(timeout=30_000)
            expect(
                history.get_by_role("row").filter(has_text="Run echo bye").filter(has_text="stopped")
            ).to_be_visible()
        finally:
            context.close()
            browser.close()

    assert script_errors == []
