"""
@file evals/run_retrieval.py
@description Command line entry of the retrieval benchmark (Z7, ADR-068).

    python evals/run_retrieval.py                       report only (floors apply)
    python evals/run_retrieval.py --baseline evals/retrieval_baseline.json
                                                        release gate (CI)
    python evals/run_retrieval.py --baseline evals/retrieval_baseline.json --update-baseline
                                                        record a new baseline
    python evals/run_retrieval.py --embedder st         the real embedding model

The benchmark lives in backend/app/evaluation/retrieval.py and needs no
database, network or API key with the default "hash" embedder.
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

    from app.evaluation.retrieval import run

    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
