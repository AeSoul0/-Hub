"""
@file backend/app/domain/models/identity.py
@description Identity, workspace, membership, session, and token models.

This module defines the foundational SQLAlchemy models for tenant isolation,
authentication, authorization, and session management.

The declarative Base is intentionally defined here and shared by the complete
domain model registry. Other persistence modules must import this Base rather
than creating an independent SQLAlchemy metadata registry.
"""

from __future__ import annotations

import enum
import secrets
from datetime import timedelta

from datetime import datetime
from sqlalchemy import (
    Boolean,
    Enum as SQLEnum,
    ForeignKey,
    String,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from app.core.clock import UTCDateTime, utc_now


class Base(DeclarativeBase):
    """Single shared metadata registry for all application ORM models."""


class RoleEnum(str, enum.Enum):
    """
    Supported application-level roles.
    """

    SYSTEM = "system"
    ADMIN = "admin"
    MEMBER = "member"
    USER = "user"
    GUEST = "guest"


class Workspace(Base):
    """
    Tenant isolation boundary.

    Every workspace-scoped operation must resolve to an explicit workspace
    before accessing tenant-sensitive resources.
    """

    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: secrets.token_urlsafe(16),
    )
    name: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        nullable=False,
    )


class User(Base):
    """
    Persistent authentication principal.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: secrets.token_urlsafe(16),
    )
    username: Mapped[str] = mapped_column(
        String,
        unique=True,
        nullable=False,
    )
    hashed_password: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        nullable=False,
    )


class WorkspaceMembership(Base):
    """
    RBAC membership linking a user to a workspace.
    """

    __tablename__ = "workspace_memberships"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: secrets.token_urlsafe(16),
    )
    user_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("users.id"),
        nullable=False,
    )
    workspace_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("workspaces.id"),
        nullable=False,
    )
    role: Mapped[RoleEnum] = mapped_column(
        SQLEnum(RoleEnum),
        default=RoleEnum.USER,
        nullable=False,
    )

    user = relationship("User")
    workspace = relationship("Workspace")


class Session(Base):
    """
    Persistent authenticated session bound to a user and workspace.
    """

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: secrets.token_urlsafe(32),
    )
    user_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("users.id"),
        nullable=False,
    )
    workspace_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("workspaces.id"),
        nullable=False,
    )
    role: Mapped[RoleEnum] = mapped_column(
        SQLEnum(RoleEnum),
        default=RoleEnum.USER,
        nullable=False,
    )
    device_id: Mapped[str | None] = mapped_column(
        ForeignKey("device_credentials.id"), nullable=True, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=lambda: utc_now() + timedelta(days=7),
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        nullable=False,
    )


class DeviceCredential(Base):
    """A named, revocable credential delegated by the owner."""

    __tablename__ = "device_credentials"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class RefreshToken(Base):
    """
    Persisted refresh-token rotation artifact.

    Only a hash of the refresh token is stored. The plaintext token must never
    be persisted in the database.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: secrets.token_urlsafe(32),
    )
    user_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("users.id"),
        nullable=False,
    )
    hashed_token: Mapped[str] = mapped_column(
        String,
        unique=True,
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=lambda: utc_now() + timedelta(days=30),
    )
    revoked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        default=utc_now,
        nullable=False,
    )


__all__ = [
    "Base",
    "RoleEnum",
    "Workspace",
    "User",
    "WorkspaceMembership",
    "Session",
    "DeviceCredential",
    "RefreshToken",
]
