"""
@file evals/run_perf.py
@description Command line entry of the performance measure (Z9, ADR-076).

    python evals/run_perf.py                     RAM, CPU and the times of Z1 (CI gate)
    python evals/run_perf.py --report perf.json  also the JSON report

The measure lives in backend/app/evaluation/perf.py: the real engine with a
model that answers at once, no database, network or API key.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


def main() -> int:
    os.environ.setdefault("AEHUB_SECRET_KEY", secrets.token_urlsafe(32))
    os.environ.setdefault("POSTGRES_URL", "postgresql://offline-eval@localhost:5432/offline-eval")
    os.environ.setdefault("AEHUB_CHECKER_MODEL", "eval-critic")
    os.environ.setdefault("AEHUB_TELEMETRY_CONSOLE", "0")

    sys.path.insert(0, str(BACKEND))

    from app.evaluation.perf import run

    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
