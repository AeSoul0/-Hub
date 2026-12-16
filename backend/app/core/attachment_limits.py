"""
@file backend/app/core/attachment_limits.py
@description Shared settings for admission and display of Nucleo attachments.
"""

from __future__ import annotations

from typing import TypedDict

from app.core.runtime_config import ATTACHMENT_SETTINGS, SPEC_BY_NAME, config_value

MEGABYTE = 1024 * 1024


class AttachmentLimits(TypedDict):
    max_files: int
    max_file_mb: float
    max_total_mb: float


def _number(name: str) -> float:
    spec = SPEC_BY_NAME[name]
    default = float(spec.default)
    try:
        value = float(config_value(name) or spec.default)
    except ValueError:
        return default
    if spec.kind == "integer" and not value.is_integer():
        return default
    return value if (spec.minimum or 0) <= value <= (spec.maximum or value) else default


def attachment_limits() -> AttachmentLimits:
    count, file_mb, total_mb = ATTACHMENT_SETTINGS
    return {
        "max_files": int(_number(count)),
        "max_file_mb": _number(file_mb),
        "max_total_mb": _number(total_mb),
    }
