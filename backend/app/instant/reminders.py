"""
@file backend/app/instant/reminders.py
@description Durable timers and reminders, with realtime delivery as a convenience.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update

from app.core import db as database
from app.core.clock import utc_now
from app.core.event_bus import event_bus
from app.domain.models.notification import Notification, NotificationReceipt

logger = logging.getLogger(__name__)

MAX_PENDING = 20
MAX_DELAY = timedelta(days=7)
MAX_TEXT = 200
RETENTION = timedelta(days=1)


@dataclass(frozen=True)
class Reminder:
    id: str
    text: str
    due: datetime
    session_id: str
    workspace_id: str


def due_at(minutes: float = 0, at: str = "", now: datetime | None = None) -> datetime:
    now = now or datetime.now()
    if at:
        try:
            hour, _, minute = at.strip().partition(":")
            when = now.replace(hour=int(hour), minute=int(minute or 0), second=0, microsecond=0)
        except ValueError as exc:
            raise ValueError(f"'{at}' is not a time of day (HH:MM).") from exc
        if when <= now:
            when += timedelta(days=1)
        return when
    if not 0 < minutes <= MAX_DELAY.total_seconds() / 60:
        raise ValueError("A reminder needs a time between now and 7 days away.")
    return now + timedelta(minutes=minutes)


def _reminder(row: Notification) -> Reminder:
    return Reminder(
        row.id, str(row.payload["text"]), row.due_at.astimezone(), row.session_id, row.workspace_id
    )


def schedule(text: str, due: datetime, session_id: str, workspace_id: str) -> Reminder:
    return schedule_many([(text, due)], session_id, workspace_id)[0]


def schedule_many(
    entries: Sequence[tuple[str, datetime]],
    session_id: str,
    workspace_id: str,
) -> list[Reminder]:
    """Schedule all phases together so a rejected phase leaves no partial timer."""
    now = utc_now()
    rows = []
    for text, due in entries:
        text = " ".join(text.split())[:MAX_TEXT]
        if not text:
            raise ValueError("A reminder needs a text.")
        # Naive input is the time of the machine running ÆHub.
        due = due.astimezone()
        if due - now > MAX_DELAY:
            raise ValueError("A reminder can be at most 7 days away.")
        rows.append(
            Notification(
                id=uuid.uuid4().hex,
                workspace_id=workspace_id,
                session_id=session_id,
                kind="reminder",
                payload={"text": text},
                due_at=due,
                expires_at=due + RETENTION,
            )
        )

    with database.SessionLocal() as db:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(
                select(func.pg_advisory_xact_lock(func.hashtext("aehub-reminders:" + workspace_id)))
            )
        count = db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.workspace_id == workspace_id,
                Notification.kind == "reminder",
                Notification.due_at > now,
            )
        )
        if (count or 0) >= MAX_PENDING:
            raise ValueError(f"There are already {MAX_PENDING} reminders waiting.")
        if (count or 0) + len(rows) > MAX_PENDING:
            raise ValueError(
                f"The timer needs {len(rows)} reminder slots and only {MAX_PENDING - (count or 0)} are available."
            )
        result = [_reminder(row) for row in rows]
        db.add_all(rows)
        db.commit()
        return result


def pending(workspace_id: str) -> list[Reminder]:
    with database.SessionLocal() as db:
        rows = db.scalars(
            select(Notification)
            .where(
                Notification.workspace_id == workspace_id,
                Notification.kind == "reminder",
                Notification.due_at > utc_now(),
            )
            .order_by(Notification.due_at, Notification.id)
        )
        return [_reminder(row) for row in rows]


def cancel(reminder_id: str, workspace_id: str) -> bool:
    with database.SessionLocal() as db:
        removed = db.scalar(
            delete(Notification)
            .where(
                Notification.id == reminder_id,
                Notification.workspace_id == workspace_id,
                Notification.kind == "reminder",
                Notification.due_at > utc_now(),
            )
            .returning(Notification.id)
        )
        db.commit()
        return removed is not None


def _claim_announcements() -> list[Reminder]:
    now = utc_now()
    with database.SessionLocal() as db:
        rows = db.scalars(
            update(Notification)
            .where(
                Notification.kind == "reminder",
                Notification.due_at <= now,
                Notification.expires_at > now,
                Notification.announced_at.is_(None),
            )
            .values(announced_at=now)
            .returning(Notification)
        )
        reminders = [_reminder(row) for row in rows]
        db.commit()
        return reminders


async def announce_due() -> None:
    """Claim the live hint once. The durable inbox can still recover it."""
    for reminder in await asyncio.to_thread(_claim_announcements):
        try:
            await event_bus.publish(
                reminder.session_id,
                "reminder.due",
                {
                    "id": reminder.id,
                    "text": reminder.text,
                    "due": reminder.due.isoformat(timespec="minutes"),
                },
                workspace_id=reminder.workspace_id,
            )
        except Exception:  # noqa: BLE001 - the inbox remains available for another read
            logger.warning("Realtime delivery failed for reminder %s", reminder.id)


def _prune_expired() -> None:
    now = utc_now()
    with database.SessionLocal() as db:
        db.execute(delete(NotificationReceipt).where(NotificationReceipt.expires_at <= now))
        db.execute(delete(Notification).where(Notification.expires_at <= now))
        db.commit()


async def run_scheduler() -> None:
    iteration = 0
    while True:
        try:
            await announce_due()
            if iteration % 60 == 0:
                await asyncio.to_thread(_prune_expired)
        except Exception:
            logger.exception("Could not check scheduled reminders")
        iteration += 1
        await asyncio.sleep(1)
