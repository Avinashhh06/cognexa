"""In-app notifications service."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import Notification, User


class NotificationService:
    @staticmethod
    def create(db: Session, *, user_id: uuid.UUID, title: str, body: str, kind: str = "info", link: str | None = None) -> Notification:
        n = Notification(user_id=user_id, title=title[:200], body=body, kind=kind, link=link)
        db.add(n)
        db.flush()
        return n

    @staticmethod
    def list_for_user(db: Session, user: User, *, unread_only: bool = False) -> list[Notification]:
        stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50)
        if unread_only:
            stmt = stmt.where(Notification.is_read == False)  # noqa: E712
        return list(db.scalars(stmt).all())

    @staticmethod
    def mark_read(db: Session, user: User, notification_id: uuid.UUID) -> Notification:
        n = db.get(Notification, notification_id)
        if not n or n.user_id != user.id:
            raise NotFoundError("Notification not found.")
        n.is_read = True
        n.read_at = datetime.now(timezone.utc)
        db.flush()
        db.refresh(n)
        return n
