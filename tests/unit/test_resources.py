"""
@file tests/unit/test_resources.py
@description The resource profile of a subagent (Z10, ADR-078): the class is
guessed from whole words of the task, and every class fits a PC with 8 GB.
"""

from __future__ import annotations

import pytest

from app.agent_engine.resources import (
    PROFILES,
    InsufficientResources,
    ResourceManager,
    TaskClass,
)


@pytest.mark.parametrize(
    "task, expected",
    [
        ("Summarise this video about volcanoes", TaskClass.HEAVY),
        ("Describe the photos of the trip", TaskClass.VISION),
        ("Read the OCR of the receipt", TaskClass.VISION),
        ("Navigate the website and find the price", TaskClass.BROWSER),
        ("Check my calendar for tomorrow", TaskClass.LIGHT),
        # Inside other words they mean nothing.
        ("Imagine a short story", TaskClass.STANDARD),
        ("Make a shopping list", TaskClass.STANDARD),
        ("Explain the mapping between the tables", TaskClass.STANDARD),
        ("Who will surrender first?", TaskClass.STANDARD),
    ],
)
def test_the_class_comes_from_whole_words(task, expected):
    assert ResourceManager.classify_task(task) == expected


def test_every_class_fits_a_pc_with_8_gb():
    # The user's PC: 7.7 GB in all, a good part taken by the system and the stack.
    for profile in PROFILES.values():
        assert profile.max_ram_mb <= 1024


def test_a_subagent_gets_its_profile_when_the_ram_is_there(monkeypatch):
    monkeypatch.setattr(ResourceManager, "free_ram_mb", classmethod(lambda cls: 2048.0))
    assert ResourceManager.allocate("Summarise this video") is PROFILES[TaskClass.HEAVY]
    assert ResourceManager.allocate("Say hello") is PROFILES[TaskClass.STANDARD]


def test_too_little_free_ram_is_refused_with_the_numbers(monkeypatch):
    monkeypatch.setattr(ResourceManager, "free_ram_mb", classmethod(lambda cls: 300.0))
    assert ResourceManager.allocate("Say hello") is PROFILES[TaskClass.STANDARD]
    with pytest.raises(InsufficientResources, match="300 MB free, 512 MB needed"):
        ResourceManager.allocate("Navigate the website")
