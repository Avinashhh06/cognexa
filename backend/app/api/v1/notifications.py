"""Notifications endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter

from app.schemas.common import ResponseModel
from app.security.deps import CurrentUser, DbSession
from app.services.notifications import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse(ResponseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    link: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


@router.get("", response_model=list[NotificationResponse])
def list_notifications(user: CurrentUser, db: DbSession, unread_only: bool = False):
    return NotificationService.list_for_user(db, user, unread_only=unread_only)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(notification_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return NotificationService.mark_read(db, user, notification_id)
