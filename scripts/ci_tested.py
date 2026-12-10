"""
@file scripts/ci_tested.py
@description The release gate (ADR-090): were the four test jobs of ci.yml
green on a commit? Read by the `tested` job of ci.yml on a version tag and by
release.yml before it tags main, so both apply the same rule.

    gh api "repos/$REPO/commits/$SHA/check-runs?per_page=100" \
      --jq '[.check_runs[] | select(.app.slug == "github-actions") | {id, name, conclusion}]' \
      | python3 scripts/ci_tested.py

Exit 0 when each test job's newest attempt that ran succeeded, 1 otherwise.
A re-run leaves the old attempt in the list: the newest (highest id) counts.
A tag run skips the tests of a commit main already tested: skipped attempts
do not count. The test jobs live in workflows called from ci.yml, so GitHub
names their checks "<name in ci.yml> / <name of the job>": "linux / test",
"docker / images", "windows / launcher", "windows / backend". The names
they had before are accepted too ("windows / backend-windows" after ci.yml
was split, "backend-windows" before), so a commit tested before a rename can
still be released. Only the standard library is used.
"""

from __future__ import annotations

import json
import sys
from typing import Dict, Iterable, List, Mapping, Optional

# Each test job (its id in the called workflow) and the check name it has now.
REQUIRED = ("build-and-test", "docker-images", "windows-launcher", "backend-windows")
CHECK_NAMES = {
    "build-and-test": "linux / test",
    "docker-images": "docker / images",
    "windows-launcher": "windows / launcher",
    "backend-windows": "windows / backend",
}


def job_of(check_name: str) -> Optional[str]:
    """The required test job a check run belongs to, or None."""
    for job in REQUIRED:
        if check_name in (CHECK_NAMES[job], job) or check_name.endswith(" / " + job):
            return job
    return None


def newest_attempts(runs: Iterable[Mapping[str, object]]) -> Dict[str, Mapping[str, object]]:
    """The newest attempt that ran of each required job, by job name."""
    newest: Dict[str, Mapping[str, object]] = {}
    for run in sorted(runs, key=lambda run: int(str(run["id"]))):
        job = job_of(str(run.get("name", "")))
        if job is not None and run.get("conclusion") != "skipped":
            newest[job] = run
    return newest


def not_green(runs: Iterable[Mapping[str, object]]) -> List[str]:
    """The required jobs that are missing or whose newest attempt did not succeed."""
    newest = newest_attempts(runs)
    return sorted(job for job in REQUIRED if newest.get(job, {}).get("conclusion") != "success")


def main(stdin: str) -> int:
    bad = not_green(json.loads(stdin or "[]"))
    if bad:
        print(f"Not tested green on this commit: {bad}. Release a commit of main whose CI passed.")
        return 1
    print("The four test jobs succeeded on this commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin.read()))
