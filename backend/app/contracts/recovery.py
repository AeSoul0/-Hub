"""
@file backend/app/contracts/recovery.py
@description The original, authenticated request to investigate a run or
try it again, and the bounded evidence copied from that run.
"""

from __future__ import annotations

from typing import Literal, TypedDict

RecoveryMode = Literal["retry", "analyze", "repair"]


class RecoveryContext(TypedDict):
    mode: RecoveryMode
    evidence: str


RECOVERY_INSTRUCTIONS: dict[RecoveryMode, str] = {
    "analyze": (
        "Diagnose the previous run from the recorded evidence. Describe what failed, the likely cause, "
        "and what would fix it. Distinguish evidence from uncertainty. This request is for analysis only."
    ),
    "retry": (
        "Diagnose the failure before retrying the original task. Reuse verified work and avoid repeating "
        "actions that already succeeded. Choose a different approach where the evidence supports it. "
        "Ask for any missing source, prerequisite, or authorization and report what you actually verified."
    ),
    "repair": (
        "Diagnose the failure and apply a correction within the original task and existing approvals. "
        "Verify the correction before claiming success. Reuse verified work and avoid repeating actions "
        "that already succeeded. Ask for anything still needed to fix the problem."
    ),
}
