"""
@file tests/unit/test_release_decision.py
@description When main deserves a release, and which version (ADR-090).
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release_decision.py"
_spec = importlib.util.spec_from_file_location("release_decision", SCRIPT)
rd = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
sys.modules["release_decision"] = rd
_spec.loader.exec_module(rd)  # type: ignore[union-attr]


def _log(*commits: tuple) -> list:
    text = ""
    for subject, files in commits:
        text += f"@@{subject}\n" + "".join(f"{status}\t{path}\n" for status, path in files) + "\n"
    return rd.parse_log(text)


def test_only_docs_tests_and_ci_never_release():
    commits = _log(
        ("Docs in English", [("M", "docs/guide.md"), ("A", "docs/adr/ADR-091-X.md")]),
        ("Tests for the cache", [("M", "tests/unit/test_cache.py"), ("M", "frontend/tests/runs.test.tsx")]),
        ("CI: pin an action", [("M", ".github/workflows/ci.yml")]),
        ("Readme of the desktop", [("M", "desktop/README.md")]),
    )
    decision = rd.decide("v1.0.1", commits, days_since_last=30)
    assert decision.release is False and "nothing that ships" in decision.reason


def test_dev_only_dependency_bumps_do_not_ship():
    commits = _log(("build(deps-dev): bump vitest from 5.1.1 to 5.1.2 in /frontend", [("M", "frontend/package-lock.json")]))
    assert rd.decide("v1.0.1", commits, 30).release is False
    runtime = _log(("build(deps): bump next in /frontend", [("M", "frontend/package-lock.json")]))
    assert rd.decide("v1.0.1", runtime, 30).release is True


def test_a_shipped_change_waits_for_the_cadence_unless_security_or_forced():
    commits = _log(("Style the dropdowns", [("M", "frontend/src/components/ui/Select.tsx")]))
    waiting = rd.decide("v1.0.1", commits, days_since_last=0.5)
    assert waiting.release is False and "wait" in waiting.reason

    due = rd.decide("v1.0.1", commits, days_since_last=rd.MIN_DAYS)
    assert (due.release, due.version) == (True, "1.0.2")

    assert rd.decide("v1.0.1", commits, 0.5, force=True).release is True

    fix = _log(("Fix a security hole in the MCP bridge", [("M", "backend/app/skills/mcp_bridge.py")]))
    urgent = rd.decide("v1.0.1", fix, 0.1)
    assert urgent.release is True and "security" in urgent.reason


def test_a_new_adr_makes_a_minor_and_the_config_can_choose_higher():
    commits = _log(
        ("Device access (ADR-089)", [("M", "backend/app/api/auth.py"), ("A", "docs/adr/ADR-089-Remote.md")]),
    )
    assert rd.decide("v1.0.1", commits, 5).version == "1.1.0"

    patch = _log(("Fix a label", [("M", "frontend/src/lib/i18n.tsx")]))
    assert rd.decide("v1.0.1", patch, 5).version == "1.0.2"
    # tauri.conf.json names a higher version: the owner's choice wins.
    assert rd.decide("v1.0.1", patch, 5, configured="2.0.0").version == "2.0.0"
    # A lower or equal one is ignored: a tag never goes backwards.
    assert rd.decide("v1.0.1", patch, 5, configured="1.0.1").version == "1.0.2"
    # An edited ADR is not a new decision.
    edited = _log(("Fix ADR typo", [("M", "docs/adr/ADR-089-Remote.md"), ("M", "backend/app/api/auth.py")]))
    assert rd.decide("v1.0.1", edited, 5).version == "1.0.2"


def test_the_first_release_and_renames():
    commits = _log(("Move the engine", [("R100", "backend/app/old.py\tbackend/app/new.py")]))
    assert commits[0].files == [("R", "backend/app/new.py")]
    assert rd.decide(None, commits, 1e9).version == "0.0.1"


def test_the_command_line_writes_github_outputs(tmp_path):
    log = tmp_path / "changes.txt"
    log.write_text("@@Fix the voice switch\nM\tfrontend/src/components/nucleo/CommandDock.tsx\n", encoding="utf-8")
    config = tmp_path / "tauri.conf.json"
    config.write_text('{"version": "1.0.2"}', encoding="utf-8")
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--last-tag", "v1.0.1", "--days", "3", "--log", str(log), "--tauri-config", str(config)],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    assert out[0] == "release=true" and out[1] == "version=1.0.2" and out[2].startswith("reason=")
