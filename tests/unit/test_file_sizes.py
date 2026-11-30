"""
@file tests/unit/test_file_sizes.py
@description Z2: the check that keeps every frontend file within 400 lines
(scripts/check_file_sizes.py) passes on the repository, finds a file that
is too long, and keeps the list of files still to split only shrinking.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_file_sizes.py"


@pytest.fixture
def check():
    spec = importlib.util.spec_from_file_location("check_file_sizes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(root: Path, relative: str, lines: int) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x\n" * lines, encoding="utf-8")


def _sandbox(check, tmp_path, monkeypatch, larger):
    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "SOURCES", tmp_path / "frontend" / "src")
    monkeypatch.setattr(check, "LARGER", larger)


def test_the_repository_passes(check):
    assert check.problems() == []


def test_a_new_file_over_the_limit_fails(check, tmp_path, monkeypatch):
    _sandbox(check, tmp_path, monkeypatch, {})
    _write(tmp_path, "frontend/src/components/Big.tsx", 401)
    _write(tmp_path, "frontend/src/components/Small.tsx", 400)
    _write(tmp_path, "frontend/src/notes.md", 900)
    [problem] = check.problems()
    assert problem.startswith("frontend/src/components/Big.tsx: 401 lines")


def test_a_listed_file_may_shrink_but_not_grow(check, tmp_path, monkeypatch):
    _sandbox(check, tmp_path, monkeypatch, {"frontend/src/page.tsx": 500})
    _write(tmp_path, "frontend/src/page.tsx", 480)
    assert check.problems() == []
    _write(tmp_path, "frontend/src/page.tsx", 501)
    [problem] = check.problems()
    assert "may not grow past 500" in problem


def test_a_split_or_removed_file_leaves_the_list(check, tmp_path, monkeypatch):
    _sandbox(check, tmp_path, monkeypatch, {"frontend/src/page.tsx": 500, "frontend/src/gone.css": 450})
    _write(tmp_path, "frontend/src/page.tsx", 390)
    problems = check.problems()
    assert any("page.tsx: 390 lines, now within 400: remove it" in line for line in problems)
    assert any("gone.css: listed in LARGER but missing" in line for line in problems)
