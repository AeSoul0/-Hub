"""
@file evals/run_tool_choice.py
@description Command line entry of the tool choice benchmark (Z8, ADR-073).

    python evals/run_tool_choice.py                       report only (the floor applies)
    python evals/run_tool_choice.py --baseline evals/tool_choice_baseline.json
                                                        release gate (CI)
    python evals/run_tool_choice.py --baseline evals/tool_choice_baseline.json --update-baseline
                                                        record a new baseline

The benchmark lives in backend/app/evaluation/tool_choice.py: the product's
skills and skill index, no database, network or API key.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


def main() -> int:
    # Settings() fails closed without these; the benchmark never uses them.
    os.environ.setdefault("AEHUB_SECRET_KEY", secrets.token_urlsafe(32))
    os.environ.setdefault("POSTGRES_URL", "postgresql://offline-eval@localhost:5432/offline-eval")
    os.environ.setdefault("AEHUB_TELEMETRY_CONSOLE", "0")

    sys.path.insert(0, str(BACKEND))

    from app.evaluation.tool_choice import run

    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
