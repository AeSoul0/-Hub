"""
@file scripts/check_file_sizes.py
@description Z2 check, run in CI: no frontend source file (TypeScript, TSX,
CSS) is longer than LIMIT lines, so each stays readable on its own.

The files still longer are listed in LARGER with their length when the check
came in. Each is split in its own pull request; meanwhile it may shrink but
not grow, and once it is within LIMIT it must leave the list, which then
only shrinks.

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
LARGER = {
    "frontend/src/components/control-plane/control.module.css": 1103,
    "frontend/src/components/nucleo/nucleo.module.css": 1060,
    "frontend/src/app/control-plane/system/page.tsx": 950,
    "frontend/src/app/control-plane/tools/page.tsx": 857,
    "frontend/src/app/control-plane/voice/page.tsx": 846,
    "frontend/src/lib/nucleo/runs.ts": 734,
    "frontend/src/app/control-plane/runs/page.tsx": 666,
    "frontend/src/app/control-plane/memory/page.tsx": 598,
    "frontend/src/app/control-plane/home/page.tsx": 595,
    "frontend/src/app/control-plane/documents/page.tsx": 525,
    "frontend/src/components/control-plane/RunDetailView.tsx": 524,
    "frontend/src/components/nucleo/Orb.tsx": 513,
    "frontend/src/app/control-plane/skills/page.tsx": 498,
    "frontend/src/app/control-plane/setup/page.tsx": 468,
    "frontend/src/lib/nucleo/engine.ts": 463,
    "frontend/src/lib/nucleo/models.ts": 440,
    "frontend/src/components/control-plane/RoleEditor.tsx": 421,
}


def line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def problems() -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for path in sorted(SOURCES.rglob("*")):
        if path.suffix not in SUFFIXES or not path.is_file():
            continue
        relative = path.relative_to(ROOT).as_posix()
        lines = line_count(path)
        allowed = LARGER.get(relative)
        if allowed is None:
            if lines > LIMIT:
                found.append(f"{relative}: {lines} lines, more than {LIMIT}: split it")
            continue
        seen.add(relative)
        if lines > allowed:
            found.append(f"{relative}: {lines} lines, it may not grow past {allowed} until it is split")
        elif lines <= LIMIT:
            found.append(f"{relative}: {lines} lines, now within {LIMIT}: remove it from LARGER")
    for relative in sorted(set(LARGER) - seen):
        found.append(f"{relative}: listed in LARGER but missing: remove it from the list")
    return found


def main() -> int:
    found = problems()
    for line in found:
        print(line)
    if found:
        print(f"\n{len(found)} file(s) to fix (limit {LIMIT} lines, scripts/check_file_sizes.py).")
        return 1
    print(f"Frontend files within {LIMIT} lines, {len(LARGER)} still to split.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
