"""
@file backend/app/domain/models/settings.py
@description Settings edited from the Control Plane (M12).

One row per edited setting, keyed by its environment name (see
app.core.runtime_config). A setting without a row falls back to the
environment. A separate table, as was the rule before migrations (D1,
ADR-031).
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import UTCDateTime, utc_now
from app.domain.models.identity import Base


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    updated_by: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


__all__ = ["AppSetting"]
