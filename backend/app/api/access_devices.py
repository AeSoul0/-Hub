"""
@file backend/app/api/access_devices.py
@description Enroll and revoke credentials for the owner's other devices.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field, SecretStr, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DBSession

from app.api.shapes import Shape
from app.core.clock import utc_now
from app.core.db import get_db
from app.core.security import IdentityService, hash_session_token, resolve_session
from app.domain.models.identity import DeviceCredential, RoleEnum, Session

router = APIRouter(prefix="/api/system/access-devices", tags=["device access"])
DEVICE_KEY_PREFIX = "aehub_device_"


class DeviceEnrollment(Shape):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    confirm: bool = False


class AccessDevice(Shape):
    id: str
    name: str
    created_at: datetime
    last_used_at: datetime | None


class EnrolledDevice(Shape):
    device: AccessDevice
    key: str = Field(description="Device credential returned once. Store it privately.")


class DeviceRevocation(Shape):
    revoked: bool


def primary_admin(session: Session = Depends(resolve_session)) -> Session:
    if session.role != RoleEnum.ADMIN or session.device_id is not None:
        raise HTTPException(status_code=403, detail="Sign in with the owner's access key to manage devices.")
    return session


def _view(device: DeviceCredential) -> AccessDevice:
    return AccessDevice(
        id=device.id, name=device.name, created_at=device.created_at, last_used_at=device.last_used_at
    )


@router.get("", response_model=list[AccessDevice])
def list_devices(
    session: Session = Depends(primary_admin), db: DBSession = Depends(get_db)
) -> list[AccessDevice]:
    devices = db.scalars(
        select(DeviceCredential)
        .where(
            DeviceCredential.workspace_id == session.workspace_id,
            DeviceCredential.user_id == session.user_id,
        )
        .order_by(DeviceCredential.created_at, DeviceCredential.id)
    )
    return [_view(device) for device in devices]


@router.post("", status_code=201, response_model=EnrolledDevice)
def enroll_device(
    payload: DeviceEnrollment,
    response: Response,
    session: Session = Depends(primary_admin),
    db: DBSession = Depends(get_db),
) -> EnrolledDevice:
    if not payload.confirm:
        raise HTTPException(status_code=428, detail="Confirm that this device can act as the owner.")
    key = DEVICE_KEY_PREFIX + secrets.token_urlsafe(32)
    device = DeviceCredential(
        id=secrets.token_urlsafe(16),
        user_id=session.user_id,
        workspace_id=session.workspace_id,
        name=payload.name,
        token_hash=hash_session_token(key),
    )
    db.add(device)
    db.flush()
    result = EnrolledDevice(device=_view(device), key=key)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.delete("/{device_id}", response_model=DeviceRevocation)
def revoke_device(
    device_id: str,
    session: Session = Depends(primary_admin),
    db: DBSession = Depends(get_db),
) -> DeviceRevocation:
    device = db.scalar(
        select(DeviceCredential)
        .where(
            DeviceCredential.id == device_id,
            DeviceCredential.workspace_id == session.workspace_id,
            DeviceCredential.user_id == session.user_id,
        )
        .with_for_update()
    )
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found.")
    db.execute(delete(Session).where(Session.device_id == device.id))
    db.delete(device)
    db.commit()
    return DeviceRevocation(revoked=True)


def exchange_device_key(db: DBSession, credential: SecretStr) -> str | None:
    """Create the cookie session while holding the same row lock as revocation."""
    device = db.scalar(
        select(DeviceCredential)
        .where(DeviceCredential.token_hash == hash_session_token(credential.get_secret_value()))
        .with_for_update()
    )
    if device is None:
        return None
    device.last_used_at = utc_now()
    return IdentityService.create_session(
        db, device.user_id, device.workspace_id, RoleEnum.ADMIN, device_id=device.id
    )
