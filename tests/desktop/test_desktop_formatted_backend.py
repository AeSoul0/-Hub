"""
@file tests/desktop/test_desktop_formatted_backend.py
@description PR 1 of the architecture plan: the backend formatted at 120
columns, with no call kept one argument per line by a trailing comma, and
four functions nothing called removed. On the system the app runs on
(Windows and Linux).

Where that goes wrong:

- a module edited later and not formatted: `ruff format --check` fails;
- a Windows checkout (core.autocrlf) gives the files CRLF line endings: the
  same source must still read as formatted, or every Windows contributor
  would see the whole backend as changed;
- joining lines moved a `# type: ignore` or a `# noqa` onto a statement it
  was not written for, or made a line the bytecode compiler refuses: every
  module must compile, and the installed app imports them with `python -I`
  (no current folder, no PYTHONPATH);
- a removed function still named somewhere: an import of it would only
  fail when that path runs.

Needs no PostgreSQL: it runs wherever the desktop suite runs.
"""

from __future__ import annotations

import importlib.util
import py_compile
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FORMATTED = ["app", "main.py", "desktop.py", "acp.py"]

# Removed in PR 1: nothing in ÆHub called them.
REMOVED = {
    "app.llm_config.pricing": "configured_price_models",
    "app.llm_config.gemini_plan": "_quota_said",
    "app.api.approvals": "_parked_arguments",
    "app.instant.installed_apps": "_desktop_entry",
}


def _ruff() -> List[str]:
    if importlib.util.find_spec("ruff") is None:
        pytest.skip("ruff is not installed here (requirements-dev.txt)")
    return [sys.executable, "-m", "ruff"]


def _modules() -> List[Path]:
    files = [path for path in (BACKEND / "app").rglob("*.py") if "__pycache__" not in path.parts]
    return sorted(files) + [BACKEND / name for name in FORMATTED[1:]]


def test_backend_is_formatted() -> None:
    result = subprocess.run(
        [*_ruff(), "format", "--check", *FORMATTED], cwd=BACKEND, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, (
        f"Run `ruff format {' '.join(FORMATTED)}` in backend/:\n{result.stdout}{result.stderr}"
    )


def test_the_configuration_keeps_short_calls_on_one_line() -> None:
    pyproject = (BACKEND / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r"^line-length = 120$", pyproject, re.MULTILINE)
    assert re.search(r"^skip-magic-trailing-comma = true$", pyproject, re.MULTILINE)
    # isort must agree with the formatter, or ruff warns on every run.
    assert re.search(r"^split-on-trailing-comma = false$", pyproject, re.MULTILINE)


def test_a_crlf_checkout_still_reads_as_formatted(tmp_path: Path) -> None:
    """Windows with core.autocrlf: the same module with CRLF endings is formatted too."""
    ruff = _ruff()
    shutil.copy(BACKEND / "pyproject.toml", tmp_path / "pyproject.toml")
    sources = [BACKEND / "app" / "instant" / "matcher.py", BACKEND / "app" / "api" / "approvals.py"]
    for source in sources:
        text = source.read_text(encoding="utf-8").replace("\n", "\r\n")
        (tmp_path / source.name).write_bytes(text.encode("utf-8"))
    result = subprocess.run(
        [*ruff, "format", "--check", *(source.name for source in sources)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_every_module_compiles(tmp_path: Path) -> None:
    for index, module in enumerate(_modules()):
        py_compile.compile(str(module), cfile=str(tmp_path / f"{index}.pyc"), doraise=True)


def test_no_suppression_comment_stands_alone() -> None:
    """A `# type: ignore` or `# noqa` must still follow code, never be a line of its own."""
    alone = re.compile(r"^\s*#\s*(?:type:\s*ignore|noqa)\b")
    found = [
        f"{module.relative_to(BACKEND)}:{number}"
        for module in _modules()
        for number, line in enumerate(module.read_text(encoding="utf-8").splitlines(), 1)
        if alone.match(line)
    ]
    assert found == []


@pytest.mark.parametrize("module", sorted(REMOVED))
def test_removed_functions_are_gone_and_named_nowhere(module: str) -> None:
    name = REMOVED[module]
    code = f"import importlib, sys; m = importlib.import_module({module!r}); sys.exit(1 if hasattr(m, {name!r}) else 0)"
    # As the installed app runs the engine: isolated mode, backend/ alone on the path.
    result = subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(BACKEND)!r}); {code}"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    pattern = re.compile(rf"\b{re.escape(name)}\b")
    users = [
        str(path.relative_to(ROOT))
        for folder in ("backend", "tests", "scripts", "evals")
        for path in (ROOT / folder).rglob("*.py")
        if path != Path(__file__).resolve() and pattern.search(path.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert users == []
