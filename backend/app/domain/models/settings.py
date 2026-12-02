"""
@file backend/app/domain/models/settings.py
@description Settings edited from the Control Plane (M12).

One row per edited setting, keyed by its environment name (see
app.core.runtime_config). A setting without a row falls back to the
environment. A separate table, as was the rule before migrations (D1,
ADR-031).
"""

from __future__ import annotations


from sqlalchemy import Column, String, Text

from app.domain.models.identity import Base
from app.core.clock import UTCDateTime, utc_now


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(
        String(64),
        primary_key=True,
    )

    value = Column(
        Text,
        nullable=False,
    )

    updated_by = Column(
        String,
        nullable=True,
    )

    updated_at = Column(
        UTCDateTime,
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


__all__ = ["AppSetting"]
