"""
@file scripts/release_decision.py
@description Whether main deserves a release now, and which version (ADR-090).

The daily release workflow asks this script. A release is worth it when:
- something that ships changed since the last tag: the backend's code and
  requirements, the frontend's sources, the desktop app, the launcher, the
  Compose file. Documentation, tests, evals and CI alone do not ship, and
  neither do development-only dependency bumps (`build(deps-dev)`);
- the last release is at least MIN_DAYS old, so a busy week gives one
  release, not ten; a security fix does not wait.

The version is the last tag's next patch; a new ADR since the last tag (a
decision, so a feature) makes it the next minor. A major is never automatic.
When desktop/src-tauri/tauri.conf.json already names a higher version, that
one wins: the owner can always choose.

Usage (the workflow):
    python scripts/release_decision.py --last-tag v1.0.1 --days 3.5 \
        --tauri-config desktop/src-tauri/tauri.conf.json --log changes.txt
where changes.txt is `git log --name-status --format='@@%s' v1.0.1..HEAD`.
It prints `release=true|false`, `version=…` and `reason=…` lines for
$GITHUB_OUTPUT.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

MIN_DAYS = 2.0

# What ends up in the installed app or the Docker images.
SHIPPED = (
    "backend/app/",
    "backend/alembic/",
    "backend/main.py",
    "backend/desktop.py",
    "backend/requirements",
    "backend/dockerfile",
    "backend/sandbox.dockerfile",
    "frontend/src/",
    "frontend/public/",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/next.config",
    "frontend/dockerfile",
    "desktop/",
    "docker-compose.yaml",
    "scripts/aehub.py",
    "scripts/make_linux_installer.py",
)
# Inside a shipped folder, still not shipped.
NOT_SHIPPED = ("desktop/scripts/smoke", "desktop/README", ".md")

DEV_ONLY = re.compile(r"^build\(deps-dev\)", re.IGNORECASE)
SECURITY = re.compile(r"\bsecurity\b|\bCVE-\d{4}-\d+|\bGHSA-", re.IGNORECASE)
NEW_ADR = re.compile(r"^docs/adr/ADR-\d+.*\.md$")
SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


@dataclass
class Commit:
    subject: str
    files: List[Tuple[str, str]] = field(default_factory=list)  # (status, path)


@dataclass
class Decision:
    release: bool
    version: str
    reason: str


def parse_log(text: str) -> List[Commit]:
    """`git log --name-status --format='@@%s'`: a subject line, then its files."""
    commits: List[Commit] = []
    for line in text.splitlines():
        if line.startswith("@@"):
            commits.append(Commit(subject=line[2:].strip()))
        elif line.strip() and commits:
            parts = line.split("\t")
            if len(parts) >= 2:
                # A rename (R100 old new) counts by its new path.
                commits[-1].files.append((parts[0][:1], parts[-1]))
    return commits


def ships(path: str) -> bool:
    return path.startswith(SHIPPED) and not any(part in path for part in NOT_SHIPPED)


def version_of(text: Optional[str]) -> Optional[Tuple[int, int, int]]:
    match = SEMVER.match((text or "").strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def decide(
    last_tag: Optional[str],
    commits: Sequence[Commit],
    days_since_last: float,
    configured: Optional[str] = None,
    force: bool = False,
) -> Decision:
    last = version_of(last_tag) or (0, 0, 0)
    shipped = [c for c in commits if not DEV_ONLY.match(c.subject) and any(ships(path) for _, path in c.files)]
    if not shipped:
        return Decision(False, "", "nothing that ships changed since the last release")

    urgent = [c for c in shipped if SECURITY.search(c.subject)]
    if not urgent and not force and days_since_last < MIN_DAYS:
        return Decision(
            False,
            "",
            f"{len(shipped)} shipped change(s) wait: the last release is {days_since_last:.1f} days old, "
            f"under {MIN_DAYS:g}",
        )

    feature = any(status == "A" and NEW_ADR.match(path) for c in commits for status, path in c.files)
    proposed = (last[0], last[1] + 1, 0) if feature else (last[0], last[1], last[2] + 1)
    chosen = version_of(configured)
    if chosen and chosen > proposed:
        proposed = chosen
    version = "{}.{}.{}".format(*proposed)

    why = "a security fix" if urgent else "forced by hand" if force and days_since_last < MIN_DAYS else (
        f"{len(shipped)} shipped change(s)"
    )
    kind = "minor (a new ADR)" if feature else "patch"
    return Decision(True, version, f"{why} since {last_tag or 'the start'}; {kind}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[2] if __doc__ else None)
    parser.add_argument("--last-tag", default="")
    parser.add_argument("--days", type=float, default=1e9, help="days since the last release")
    parser.add_argument("--log", required=True, help="git log --name-status --format='@@%%s' since the last tag")
    parser.add_argument("--tauri-config", default="")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    configured = None
    if args.tauri_config and Path(args.tauri_config).is_file():
        configured = json.loads(Path(args.tauri_config).read_text(encoding="utf-8")).get("version")

    decision = decide(
        args.last_tag or None,
        parse_log(Path(args.log).read_text(encoding="utf-8")),
        args.days,
        configured,
        args.force,
    )
    print(f"release={'true' if decision.release else 'false'}")
    print(f"version={decision.version}")
    print(f"reason={decision.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
