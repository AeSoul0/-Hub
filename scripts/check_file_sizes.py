"""
@file scripts/check_file_sizes.py
@description Z2 check, run in CI: no frontend source file (TypeScript, TSX,
CSS) is longer than LIMIT lines, and no backend Python module longer than
BACKEND_LIMIT lines, so each stays readable on its own.

The files still longer are listed in LARGER (BACKEND_LARGER) with their
length when the check came in. Each is split in its own pull request;
meanwhile it may shrink but not grow, and once it is within the limit it
must leave the list, which then only shrinks.

    python scripts/check_file_sizes.py         # exit 1 and list what is wrong

Only the standard library is used.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "frontend" / "src"
SUFFIXES = {".ts", ".tsx", ".css"}

LIMIT = 400

# Still to split (Roadmap 3, Z2): the most lines each may have until then.
# Empty since the two CSS modules were split (Z2): every file is within LIMIT.
LARGER: dict[str, int] = {}

# The backend's Python (app/, main.py, desktop.py, the schema revisions):
# the engine modules of about 1000 lines were split (orchestrator, runtime,
# memory store, evaluation, runs API, security), and none grows back.
BACKEND_SOURCES = ROOT / "backend"
BACKEND_SUFFIXES = {".py"}
BACKEND_LIMIT = 800

# Still to split: the most lines each may have until then. Empty: every
# backend module is within the limit. mcp_bridge.py left the list once split
# into mcp_servers.py and mcp_connection.py, as security.py left it once
# split into principal.py, identity_service.py and policy_engine.py.
BACKEND_LARGER: dict[str, int] = {}


def line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def _check(
    sources: Path, suffixes: set[str], limit: int, larger: dict[str, int], name: str
) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for path in sorted(sources.rglob("*")):
        if path.suffix not in suffixes or not path.is_file():
            continue
        relative = path.relative_to(ROOT).as_posix()
        # Generated, not written: the types from the OpenAPI schema (Z3).
        if "/gen/" in relative or "__pycache__" in relative:
            continue
        lines = line_count(path)
        allowed = larger.get(relative)
        if allowed is None:
            if lines > limit:
                found.append(f"{relative}: {lines} lines, more than {limit}: split it")
            continue
        seen.add(relative)
        if lines > allowed:
            found.append(
                f"{relative}: {lines} lines, it may not grow past {allowed} until it is split"
            )
        elif lines <= limit:
            found.append(f"{relative}: {lines} lines, now within {limit}: remove it from {name}")
    for relative in sorted(set(larger) - seen):
        found.append(f"{relative}: listed in {name} but missing: remove it from the list")
    return found


def problems() -> list[str]:
    """The frontend files over LIMIT, or grown past their entry in LARGER."""
    return _check(SOURCES, SUFFIXES, LIMIT, LARGER, "LARGER")


def backend_problems() -> list[str]:
    """The backend modules over BACKEND_LIMIT, or grown past their entry in BACKEND_LARGER."""
    return _check(
        BACKEND_SOURCES, BACKEND_SUFFIXES, BACKEND_LIMIT, BACKEND_LARGER, "BACKEND_LARGER"
    )


def main() -> int:
    found = problems() + backend_problems()
    for line in found:
        print(line)
    if found:
        print(
            f"\n{len(found)} file(s) to fix (limit {LIMIT} lines for the frontend, "
            f"{BACKEND_LIMIT} for the backend, scripts/check_file_sizes.py)."
        )
        return 1
    print(f"Frontend files within {LIMIT} lines, {len(LARGER)} still to split.")
    print(f"Backend modules within {BACKEND_LIMIT} lines, {len(BACKEND_LARGER)} still to split.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
