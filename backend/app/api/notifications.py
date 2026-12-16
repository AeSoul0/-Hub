"""
@file backend/app/api/notifications.py
@description Versioned notification inbox backed by durable reminders and pending approvals.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from app.api.shapes import Shape
from app.core.clock import utc_now
from app.core.db import get_db
from app.core.security import resolve_session
from app.domain.models.audit import ApprovalRecord
from app.domain.models.identity import RoleEnum, Session
from app.domain.models.notification import Notification, NotificationReceipt

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])
NoticeKind = Literal["reminder", "approval"]
INBOX_LIMIT = 100


class Notice(Shape):
    id: str
    kind: NoticeKind
    text: str
    due_at: datetime
    expires_at: datetime
    approval_id: str | None = None


class NoticeReceipt(Shape):
    accepted: bool


def _recipient(session: Session) -> str:
    if session.device_id is not None:
        return "device:" + session.device_id
    return "owner:" + session.user_id


def _require_owner(session: Session) -> None:
    if session.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Only the owner can read these notifications.")


@router.get("", response_model=list[Notice])
def inbox(
    response: Response,
    kind: NoticeKind | None = None,
    session: Session = Depends(resolve_session),
    db: DBSession = Depends(get_db),
) -> list[Notice]:
    _require_owner(session)
    response.headers["Cache-Control"] = "no-store"
    recipient = _recipient(session)
    now = utc_now()
    received = select(NotificationReceipt.notification_id).where(
        NotificationReceipt.recipient_id == recipient
    )
    notices: list[Notice] = []
    if kind in (None, "reminder"):
        reminders = db.scalars(
            select(Notification)
            .where(
                Notification.workspace_id == session.workspace_id,
                Notification.kind == "reminder",
                Notification.due_at <= now,
                Notification.expires_at > now,
                ("reminder:" + Notification.id).not_in(received),
            )
            .order_by(Notification.due_at, Notification.id)
            .limit(INBOX_LIMIT)
        )
        notices.extend(
            Notice(
                id="reminder:" + row.id,
                kind="reminder",
                text=str(row.payload["text"]),
                due_at=row.due_at,
                expires_at=row.expires_at,
            )
            for row in reminders
        )
    if kind in (None, "approval"):
        approvals = db.scalars(
            select(ApprovalRecord)
            .where(
                ApprovalRecord.workspace_id == session.workspace_id,
                ApprovalRecord.decision.is_(None),
                ApprovalRecord.expires_at > now,
                ("approval:" + ApprovalRecord.id).not_in(received),
            )
            .order_by(ApprovalRecord.requested_at, ApprovalRecord.id)
            .limit(INBOX_LIMIT)
        )
        notices.extend(
            Notice(
                id="approval:" + row.id,
                kind="approval",
                text=row.tool,
                due_at=row.requested_at,
                expires_at=row.expires_at,
                approval_id=row.id,
            )
            for row in approvals
        )
    return sorted(notices, key=lambda row: (row.due_at, row.id))[:INBOX_LIMIT]


def _unexpired(db: DBSession, workspace_id: str, notice_id: str) -> datetime | None:
    kind, _, key = notice_id.partition(":")
    now = utc_now()
    if kind == "reminder":
        return db.scalar(
            select(Notification.expires_at).where(
                Notification.id == key,
                Notification.workspace_id == workspace_id,
                Notification.kind == kind,
                Notification.due_at <= now,
                Notification.expires_at > now,
            )
        )
    if kind == "approval":
        return db.scalar(
            select(ApprovalRecord.expires_at).where(
                ApprovalRecord.id == key,
                ApprovalRecord.workspace_id == workspace_id,
                ApprovalRecord.decision.is_(None),
                ApprovalRecord.expires_at > now,
            )
        )
    return None


@router.put("/{notice_id}/receipt", response_model=NoticeReceipt)
def acknowledge(
    notice_id: str,
    session: Session = Depends(resolve_session),
    db: DBSession = Depends(get_db),
) -> NoticeReceipt:
    _require_owner(session)
    recipient = _recipient(session)
    key = (notice_id, recipient)
    if db.get(NotificationReceipt, key) is not None:
        return NoticeReceipt(accepted=False)
    expiry = _unexpired(db, session.workspace_id, notice_id)
    if expiry is None:
        raise HTTPException(status_code=404, detail="Notification expired or unavailable.")
    db.add(
        NotificationReceipt(notification_id=notice_id, recipient_id=recipient, expires_at=expiry)
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.get(NotificationReceipt, key) is None:
            raise
        return NoticeReceipt(accepted=False)
    return NoticeReceipt(accepted=True)
