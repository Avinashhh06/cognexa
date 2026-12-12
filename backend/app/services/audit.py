"""Audit logging for sensitive operations. Never pass secrets or learner content in `details`."""
import uuid

from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.models import AuditLog
from app.security.tokens import now


def audit(db: Session, action: str, actor_id: uuid.UUID | None = None, resource_type: str | None = None,
          resource_id: object | None = None, ip: str | None = None, details: dict | None = None) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, resource_type=resource_type,
                    resource_id=str(resource_id) if resource_id else None, request_id=request_id_ctx.get(),
                    ip_address=ip, details=details or {}, created_at=now()))
