"""
@file backend/app/agent_engine/resources.py
@description Resource profiles: guesses a task's class from its text and checks the free RAM before a subagent starts.

A subagent is a model loop through the provider's API, in the backend's own
process: it loads no local model. Its RAM is what that loop and its tools use
on this computer (a browser page at most), so the profiles ask for that, and a
PC with 8 GB runs every class (Z10, ADR-078). Before, "video" asked for 16 GB
free and "image" for 8 GB, and the words were matched inside other words
("imagine", "shopping"): such subagents were always refused on a small PC.
"""

import re
from enum import Enum

import psutil


class TaskClass(str, Enum):
    """The kind of resources a task needs, guessed from its text."""

    LIGHT = "light"
    STANDARD = "standard"
    BROWSER = "browser"
    AUDIO = "audio"
    VISION = "vision"
    HEAVY = "heavy"


class ResourceProfile:
    """RAM, run time and parallelism allowed for one task class."""

    def __init__(self, task_class: TaskClass, max_ram_mb: int, max_runtime: int, max_parallel: int):
        """Store the limits of one task class."""
        self.task_class = task_class
        self.max_ram_mb = max_ram_mb
        self.max_runtime = max_runtime
        self.max_parallel = max_parallel


PROFILES = {
    TaskClass.LIGHT: ResourceProfile(
        TaskClass.LIGHT, max_ram_mb=128, max_runtime=60, max_parallel=8
    ),
    TaskClass.STANDARD: ResourceProfile(
        TaskClass.STANDARD, max_ram_mb=256, max_runtime=300, max_parallel=4
    ),
    TaskClass.BROWSER: ResourceProfile(
        TaskClass.BROWSER, max_ram_mb=512, max_runtime=600, max_parallel=2
    ),
    TaskClass.VISION: ResourceProfile(
        TaskClass.VISION, max_ram_mb=512, max_runtime=900, max_parallel=1
    ),
    TaskClass.HEAVY: ResourceProfile(
        TaskClass.HEAVY, max_ram_mb=1024, max_runtime=3600, max_parallel=1
    ),
}

# Whole words only: "imagine" is not an image, "shopping" is not a ping.
_KEYWORDS = [
    (TaskClass.HEAVY, ("video", "videos", "render", "rendering", "heavy")),
    (
        TaskClass.VISION,
        ("image", "images", "picture", "pictures", "photo", "photos", "ocr", "vision"),
    ),
    (TaskClass.BROWSER, ("scrape", "browser", "navigate", "website", "webpage")),
    (TaskClass.LIGHT, ("email", "emails", "calendar", "ping")),
]
_PATTERNS = [
    (task_class, re.compile(r"\b(" + "|".join(words) + r")\b")) for task_class, words in _KEYWORDS
]


class InsufficientResources(RuntimeError):
    """Not enough free RAM for the task's class, with the numbers."""


class ResourceManager:
    """The class of a subagent's task and the free RAM it needs."""

    @classmethod
    def classify_task(cls, task_description: str) -> TaskClass:
        """The task class from keywords in the task text."""
        text = task_description.lower()
        for task_class, pattern in _PATTERNS:
            if pattern.search(text):
                return task_class
        return TaskClass.STANDARD

    @classmethod
    def free_ram_mb(cls) -> float:
        """The RAM this computer has free now, in MB."""
        return psutil.virtual_memory().available / (1024 * 1024)

    @classmethod
    def check_availability(cls, profile: ResourceProfile) -> bool:
        """Whether the free RAM of this computer covers the profile."""
        return cls.free_ram_mb() >= profile.max_ram_mb

    @classmethod
    def allocate(cls, task_description: str) -> ResourceProfile:
        """The profile of the task; InsufficientResources when there is not enough free RAM for it."""
        task_class = cls.classify_task(task_description)
        profile = PROFILES.get(task_class, PROFILES[TaskClass.STANDARD])

        if not cls.check_availability(profile):
            raise InsufficientResources(
                f"Not enough free RAM for a {task_class.value} subagent: "
                f"{cls.free_ram_mb():.0f} MB free, {profile.max_ram_mb} MB needed."
            )

        return profile
