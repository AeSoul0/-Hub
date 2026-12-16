"""
@file tests/unit/test_settings_sections.py
@description Roadmap point 14: every setting the SETTINGS page shows sits
in exactly one of its sections (settingsSections.ts), so none is lost when
the page is regrouped, and each has its everyday name in English and Italian
(settingText.ts).
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from app.core.runtime_config import SPECS

ROOT = Path(__file__).resolve().parents[2]
SECTIONS = ROOT / "frontend" / "src" / "components" / "control-plane" / "settingsSections.ts"
TEXTS = ROOT / "frontend" / "src" / "lib" / "nucleo" / "settingText.ts"


def _page_groups(source: str) -> set[str]:
    found = re.search(r"PAGE_GROUPS[^=]*=\s*\[([^\]]*)\]", source)
    assert found, "PAGE_GROUPS is not in settingsSections.ts"
    return set(re.findall(r'"(\w+)"', found.group(1)))


def _placed(source: str) -> Counter[str]:
    # Every setting name in the lists; JSON_FIELDS is listed once and reused by ADVANCED.json.
    # The lists after PAGE_GROUPS hold settings of other groups the page shows too.
    body = source.split("export const PAGE_GROUPS")[0]
    return Counter(re.findall(r'"((?:AEHUB|OPENAI)_[A-Z_]+)"', body))


def test_every_setting_of_the_page_sits_in_one_section():
    source = SECTIONS.read_text(encoding="utf-8")
    groups = _page_groups(source)
    assert groups == {"models", "prices", "limits", "engine"}
    expected = {spec.name for spec in SPECS if spec.group in groups}
    placed = _placed(source)

    assert set(placed) == expected, (
        f"missing: {sorted(expected - set(placed))}, unknown: {sorted(set(placed) - expected)}"
    )
    assert [name for name, count in placed.items() if count > 1] == []


def test_every_setting_of_the_page_has_its_words_in_both_languages():
    source = TEXTS.read_text(encoding="utf-8")
    english, italian = source.split("\n    it: {", 1)
    groups = _page_groups(SECTIONS.read_text(encoding="utf-8"))
    for spec in SPECS:
        if spec.group not in groups:
            continue
        for language, block in (("en", english), ("it", italian)):
            entry = re.search(rf"\n        {spec.name}: {{\n            label: (.+),\n            help: (.+),\n", block)
            assert entry, f"{spec.name} has no {language} label and help in settingText.ts"
            assert entry.group(1).strip("\"'") and entry.group(2).strip("\"'")
