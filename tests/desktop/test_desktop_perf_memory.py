"""
@file tests/desktop/test_desktop_perf_memory.py
@description The memory promise (Z9, ADR-076) measured as the CI gate measures
it, on the system the desktop app runs on (Windows and Linux).

`tests/unit/test_perf.py` used to measure inside pytest, so the memory it
read was the whole suite's: every module the earlier tests had imported. It
went over the 700 MB ceiling as the suite grew (700.1 to 737 MB on the Linux
runner) while ÆHub alone stays near 110 MB. The measure now runs in a process
of its own, through `evals/run_perf.py`, and these are its edges:

- on this system, the engine alone stays under the ceiling and loads no
  local model for its first command;
- a parent that already holds a lot of memory (pytest after 1,600 tests, the
  launcher, an IDE) does not count in the child's figure;
- the report is written to and read from a folder with spaces and
  non-ASCII letters, like a Windows profile such as `C:\\Users\\Zoë Rossi`;
- a measure that cannot start ends with its reason, never with a hang or a
  report taken for a pass.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUN_PERF = ROOT / "evals" / "run_perf.py"
BACKEND = ROOT / "backend"

sys.path.insert(0, str(BACKEND))
from app.evaluation import perf  # noqa: E402 - the backend is put on the path above


def _measure(folder: Path, *extra: str) -> subprocess.CompletedProcess:
    folder.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [sys.executable, str(RUN_PERF), "--repeat", "3", "--concurrent", "4", *extra],
        cwd=BACKEND,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )


def _report(folder: Path) -> dict[str, Any]:
    report = folder / "perf.json"
    finished = _measure(folder, "--report", str(report))
    assert report.is_file(), finished.stdout + finished.stderr
    return json.loads(report.read_text(encoding="utf-8"))


def test_the_engine_alone_stays_under_the_ceiling_on_this_system(tmp_path):
    report = _report(tmp_path)

    memory = report["memory"]
    assert 0 < memory["rss_mb"] < perf.RSS_CEILING_MB, memory
    assert memory["growth_mb"] <= perf.RSS_GROWTH_MB, memory
    assert report["cold_start"]["models_loaded"] == []
    assert not [problem for problem in perf.verdict(report) if "memory" in problem]


def test_a_parent_holding_memory_does_not_count(tmp_path):
    # More than the ceiling's distance from a normal figure: if the parent's
    # memory leaked into the child's measure, the child would be over it.
    held: list[bytearray] = [bytearray(64 * 2**20) for _ in range(10)]
    held_mb = 64 * len(held)
    for block in held:
        block[::4096] = b"\x01" * len(block[::4096])  # touch every page

    report = _report(tmp_path)

    assert report["memory"]["rss_mb"] < held_mb, report["memory"]
    del held


def test_a_folder_with_spaces_and_accents_holds_the_report(tmp_path):
    folder = tmp_path / "Zoë Rossi" / "Documenti di lavoro"

    report = _report(folder)

    assert report["mode"] == "offline"
    assert (folder / "perf.json").read_text(encoding="utf-8").endswith("\n")


def test_a_measure_that_cannot_start_says_why(tmp_path):
    # A report folder that is a file: the measure runs, then cannot write.
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x", encoding="utf-8")

    finished = _measure(tmp_path, "--report", str(blocker / "perf.json"))

    assert finished.returncode != 0
    assert not (blocker / "perf.json").exists()
    assert "Error" in finished.stderr
