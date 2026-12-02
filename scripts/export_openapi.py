"""
@file scripts/export_openapi.py
@description Z3: write the backend's OpenAPI schema to frontend/openapi.json,
from which `npm run api:types` generates the frontend's types
(frontend/src/lib/api/gen/schema.ts). CI runs both and fails when either file
differs from the committed one: a backend that changes its API without the
frontend following does not pass (ADR-050).

    python scripts/export_openapi.py           # write the file
    python scripts/export_openapi.py --check   # exit 1 if it would change

Importing the app needs a few settings; placeholders are enough, since
nothing is connected to while the schema is built.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "frontend" / "openapi.json"

PLACEHOLDERS = {
    "AEHUB_SECRET_KEY": "schema-export-only",
    "POSTGRES_URL": "postgresql://schema:export@localhost:5432/schema",
    "REDIS_URL": "redis://localhost:6379/0",
    "AEHUB_CHECKER_MODEL": "schema-export-critic",
    "AEHUB_MEMORY_ENABLED": "0",
    "AEHUB_EMBEDDER": "hash",
    "AEHUB_VOICE": "off",
    "AEHUB_TELEMETRY_CONSOLE": "0",
}


def schema_text() -> str:
    for name, value in PLACEHOLDERS.items():
        os.environ.setdefault(name, value)
    sys.path.insert(0, str(ROOT / "backend"))
    import main

    return json.dumps(main.app.openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main_() -> int:
    text = schema_text()
    if "--check" in sys.argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print(
                f"{TARGET.relative_to(ROOT)} is out of date: run python scripts/export_openapi.py "
                "and npm run api:types in frontend/, and update the frontend to the new types."
            )
            return 1
        print(f"{TARGET.relative_to(ROOT)} matches the backend.")
        return 0
    TARGET.write_text(text, encoding="utf-8")
    print(f"Wrote {TARGET.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main_())
