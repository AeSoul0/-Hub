"""
@file tests/unit/test_secret_labels.py
@description Z11: every key the backend lists (SECRETS) has its name and use
in the frontend's catalog, in English and in Italian. The screenshots of the
guide showed four of them in English on the Italian pages.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.core.settings_service import SECRETS

CATALOG = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "nucleo" / "models.ts"


def test_every_key_has_its_text_in_both_languages():
    source = CATALOG.read_text(encoding="utf-8")
    start = source.index('"models.SECRET_TEXT"')
    english, italian = source[start:].split("\n        it: {", 1)
    italian = italian.split("\n    }\n);", 1)[0]
    for name, _, _ in SECRETS:
        key = re.compile(rf"\b{re.escape(name)}: \{{")
        assert key.search(english), f"{name} has no English text in SECRET_TEXT"
        assert key.search(italian), f"{name} has no Italian text in SECRET_TEXT"
