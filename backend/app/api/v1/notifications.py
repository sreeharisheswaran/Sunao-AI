"""Notifications and audit trail endpoints."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.models import AuditLog, Notification, User
from app.db.session import get_db
from app.schemas.dashboard import AuditLogOut, NotificationOut

notifications_router = APIRouter(prefix="/notifications", tags=["Notifications"])
audit_router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@notifications_router.get("", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    stmt = select(Notification).where(
        Notification.organization_id == current_user.organization_id,
        Notification.user_id == current_user.id,
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(100)).all()
    return [NotificationOut.model_validate(n) for n in rows]


@notifications_router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    notif = db.get(Notification, notification_id)
    if (
        not notif
        or notif.organization_id != current_user.organization_id
        or notif.user_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(notif)
    return NotificationOut.model_validate(notif)


@notifications_router.post("/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    rows = db.scalars(
        select(Notification).where(
            Notification.organization_id == current_user.organization_id,
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
    ).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.is_read = True
        row.read_at = now
    db.commit()
    return {"marked_read": len(rows)}


@audit_router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    stmt = select(AuditLog).where(AuditLog.organization_id == current_user.organization_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all()

    actor_ids = {r.actor_user_id for r in rows if r.actor_user_id}
    actors = (
        {
            u.id: u.full_name
            for u in db.scalars(select(User).where(User.id.in_(actor_ids))).all()
        }
        if actor_ids
        else {}
    )
    return [
        AuditLogOut(
            id=r.id,
            actor_user_id=r.actor_user_id,
            actor_name=actors.get(r.actor_user_id) if r.actor_user_id else "System",
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            action=r.action,
            summary=r.summary,
            before_json=r.before_json,
            after_json=r.after_json,
            ip_address=r.ip_address,
            created_at=r.created_at,
        )
        for r in rows
    ]
