"""
@file tests/unit/test_ci_tested.py
@description The release gate, scripts/ci_tested.py (ADR-090): a commit is
released only when each of the four test jobs' newest attempt that ran
succeeded on it, whether its check is named as before the split of ci.yml
("backend-windows") or as a job of a called workflow ("windows /
backend-windows").
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _gate():
    spec = importlib.util.spec_from_file_location("ci_tested", ROOT / "scripts" / "ci_tested.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GATE = _gate()
SPLIT = {
    "build-and-test": "build-and-test / build-and-test",
    "docker-images": "docker-images / docker-images",
    "windows-launcher": "windows / windows-launcher",
    "backend-windows": "windows / backend-windows",
}


def _runs(names, conclusion="success", start=1):
    return [{"id": start + i, "name": name, "conclusion": conclusion} for i, name in enumerate(names)]


def test_all_four_green_after_the_split():
    assert GATE.not_green(_runs(SPLIT.values())) == []


def test_all_four_green_before_the_split():
    """A commit of main tested before ci.yml was split can still be released."""
    assert GATE.not_green(_runs(SPLIT)) == []


def test_a_missing_job_is_not_green():
    names = [name for job, name in SPLIT.items() if job != "docker-images"]
    assert GATE.not_green(_runs(names)) == ["docker-images"]


def test_no_check_runs_at_all():
    assert GATE.not_green([]) == sorted(SPLIT)
    assert GATE.main("") == 1


def test_a_failed_job_is_not_green():
    runs = _runs(SPLIT.values())
    runs[3]["conclusion"] = "failure"
    assert GATE.not_green(runs) == ["backend-windows"]


def test_a_job_still_running_is_not_green():
    runs = _runs(SPLIT.values())
    runs[0]["conclusion"] = None
    assert GATE.not_green(runs) == ["build-and-test"]


def test_the_newest_attempt_counts():
    failed_then_green = _runs(SPLIT.values()) + _runs(["windows / backend-windows"], start=100)
    failed_then_green[3]["conclusion"] = "failure"
    assert GATE.not_green(failed_then_green) == []

    green_then_failed = _runs(SPLIT.values()) + _runs(["windows / backend-windows"], "failure", start=100)
    assert GATE.not_green(green_then_failed) == ["backend-windows"]


def test_the_ids_are_compared_as_numbers():
    """id 9 is older than id 10, though "9" > "10" as text."""
    runs = [
        {"id": 10, "name": "windows / backend-windows", "conclusion": "success"},
        {"id": 9, "name": "windows / backend-windows", "conclusion": "failure"},
    ] + _runs([SPLIT[job] for job in ("build-and-test", "docker-images", "windows-launcher")], start=1)
    assert GATE.not_green(runs) == []


def test_a_skipped_attempt_does_not_hide_a_green_one():
    """The tag run skips the tests: its skipped checks come last and must not count."""
    runs = _runs(SPLIT.values()) + _runs(list(SPLIT), "skipped", start=100) + _runs(["windows"], "skipped", start=200)
    assert GATE.not_green(runs) == []


def test_only_skipped_is_not_green():
    assert GATE.not_green(_runs(SPLIT.values(), "skipped")) == sorted(SPLIT)


def test_a_similar_name_is_not_a_test_job():
    """Only the exact job name, alone or after "<caller> / ", counts."""
    names = list(SPLIT.values())
    names[0] = "build-and-test-extra"
    assert GATE.not_green(_runs(names)) == ["build-and-test"]
    names[0] = "x / old build-and-test"
    assert GATE.not_green(_runs(names)) == ["build-and-test"]


def test_other_checks_are_ignored():
    runs = _runs(SPLIT.values()) + _runs(["desktop-windows / desktop-windows", "tested"], "failure", start=50)
    assert GATE.not_green(runs) == []


def test_main_prints_and_exits(capsys):
    assert GATE.main(json.dumps(_runs(SPLIT.values()))) == 0
    assert "succeeded" in capsys.readouterr().out
    assert GATE.main(json.dumps(_runs(["windows / windows-launcher"]))) == 1
    assert "Not tested green" in capsys.readouterr().out
