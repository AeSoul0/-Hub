"""
@file backend/app/domain/models/skills.py
@description Skills imported as SKILL.md files (F5, ADR-026).

One row per skill, keyed by an id; the name is unique. The whole SKILL.md
text is kept as imported, with its SHA-256, so what the agent reads is
exactly what the user was shown before turning the skill on. A new skill
starts disabled. A separate table, as was the rule before migrations (D1,
ADR-031).
"""

from __future__ import annotations


from typing import Optional
from datetime import datetime
from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.identity import Base
from app.core.clock import UTCDateTime, utc_now


class ImportedSkill(Base):
    __tablename__ = "imported_skills"

    id: Mapped[str] = mapped_column(
        String(32),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # The SKILL.md text, front matter included.
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # The https link it came from, or "file:<name>" for an uploaded file.
    source: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # JSON list of warning codes found at import (see app.skills.skill_md).
    warnings: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
    )

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    imported_by: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


__all__ = ["ImportedSkill"]
