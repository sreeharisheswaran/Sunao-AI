"""Action items and commitments tracking endpoints."""

import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.timezone import today_local
from app.db.models import ActionItem, Commitment, Customer, User, VisitRecord
from app.db.session import get_db
from app.schemas.visit import ActionItemOut, ActionItemUpdate, CommitmentOut, CommitmentUpdate
from app.services.audit import record_audit_log

action_items_router = APIRouter(prefix="/action-items", tags=["Action Items"])
commitments_router = APIRouter(prefix="/commitments", tags=["Commitments"])


def _sync_overdue_flag(due_date: date | None, current_status: str) -> str:
    if current_status == "pending" and due_date and due_date < today_local():
        return "overdue"
    return current_status


def _serialize_action_item(db: Session, item: ActionItem) -> ActionItemOut:
    cust = db.get(Customer, item.customer_id) if item.customer_id else None
    visit = db.get(VisitRecord, item.visit_id)
    exec_user = db.get(User, visit.executive_id) if visit else None
    return ActionItemOut(
        id=item.id,
        visit_id=item.visit_id,
        customer_id=item.customer_id,
        customer_name=cust.name if cust else None,
        executive_name=exec_user.full_name if exec_user else None,
        assigned_to_user_id=item.assigned_to_user_id,
        title=item.title,
        description=item.description,
        responsible_person=item.responsible_person,
        responsible_role=item.responsible_role,
        due_date=item.due_date,
        due_date_raw=item.due_date_raw,
        priority=item.priority,
        status=_sync_overdue_flag(item.due_date, item.status),
        confidence=item.confidence,
        completed_at=item.completed_at,
        created_at=item.created_at,
    )


def _serialize_commitment(db: Session, item: Commitment) -> CommitmentOut:
    cust = db.get(Customer, item.customer_id) if item.customer_id else None
    visit = db.get(VisitRecord, item.visit_id)
    exec_user = db.get(User, visit.executive_id) if visit else None
    return CommitmentOut(
        id=item.id,
        visit_id=item.visit_id,
        customer_id=item.customer_id,
        customer_name=cust.name if cust else None,
        executive_name=exec_user.full_name if exec_user else None,
        owner_type=item.owner_type,
        commitment_type=item.commitment_type,
        description=item.description,
        amount_or_quantity=item.amount_or_quantity,
        due_date=item.due_date,
        due_date_raw=item.due_date_raw,
        status=_sync_overdue_flag(item.due_date, item.status),
        confidence=item.confidence,
        resolved_at=item.resolved_at,
        created_at=item.created_at,
    )


@action_items_router.get("", response_model=list[ActionItemOut])
def list_action_items(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActionItemOut]:
    stmt = (
        select(ActionItem)
        .join(VisitRecord, VisitRecord.id == ActionItem.visit_id)
        .where(ActionItem.organization_id == current_user.organization_id)
    )
    if current_user.role == "field_executive":
        stmt = stmt.where(
            (ActionItem.assigned_to_user_id == current_user.id)
            | (VisitRecord.executive_id == current_user.id)
        )
    if priority:
        stmt = stmt.where(ActionItem.priority == priority)
    if customer_id:
        stmt = stmt.where(ActionItem.customer_id == customer_id)

    rows = db.scalars(stmt.order_by(ActionItem.due_date.asc().nulls_last(), ActionItem.created_at.desc())).all()
    items = [_serialize_action_item(db, r) for r in rows]
    if status_filter:
        items = [i for i in items if i.status == status_filter]
    return items


@action_items_router.patch("/{action_item_id}", response_model=ActionItemOut)
def update_action_item(
    action_item_id: uuid.UUID,
    payload: ActionItemUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ActionItemOut:
    item = db.get(ActionItem, action_item_id)
    if not item or item.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Action item not found.")

    visit = db.get(VisitRecord, item.visit_id)
    if current_user.role == "field_executive" and (
        item.assigned_to_user_id != current_user.id
        and (not visit or visit.executive_id != current_user.id)
    ):
        raise HTTPException(status_code=403, detail="Not permitted to update this action item.")

    before = {"status": item.status, "priority": item.priority}
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(item, k, v)
    if payload.status == "completed":
        item.completed_at = datetime.now(timezone.utc)
    elif payload.status and payload.status != "completed":
        item.completed_at = None

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="action_item",
        entity_id=item.id,
        action="action_item_updated",
        summary=f"Updated action item '{item.title}' status to '{item.status}'.",
        before_json=before,
        after_json={"status": item.status, "priority": item.priority},
        request=request,
    )
    db.commit()
    db.refresh(item)
    return _serialize_action_item(db, item)


@commitments_router.get("", response_model=list[CommitmentOut])
def list_commitments(
    status_filter: str | None = Query(default=None, alias="status"),
    owner_type: str | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CommitmentOut]:
    stmt = (
        select(Commitment)
        .join(VisitRecord, VisitRecord.id == Commitment.visit_id)
        .where(Commitment.organization_id == current_user.organization_id)
    )
    if current_user.role == "field_executive":
        stmt = stmt.where(VisitRecord.executive_id == current_user.id)
    if owner_type:
        stmt = stmt.where(Commitment.owner_type == owner_type)
    if customer_id:
        stmt = stmt.where(Commitment.customer_id == customer_id)

    rows = db.scalars(stmt.order_by(Commitment.due_date.asc().nulls_last(), Commitment.created_at.desc())).all()
    items = [_serialize_commitment(db, r) for r in rows]
    if status_filter:
        items = [i for i in items if i.status == status_filter]
    return items


@commitments_router.patch("/{commitment_id}", response_model=CommitmentOut)
def update_commitment(
    commitment_id: uuid.UUID,
    payload: CommitmentUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommitmentOut:
    item = db.get(Commitment, commitment_id)
    if not item or item.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Commitment not found.")

    visit = db.get(VisitRecord, item.visit_id)
    if current_user.role == "field_executive" and (not visit or visit.executive_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not permitted to update this commitment.")

    before = {"status": item.status}
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    if payload.status == "completed":
        item.resolved_at = datetime.now(timezone.utc)
    elif payload.status and payload.status != "completed":
        item.resolved_at = None

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="commitment",
        entity_id=item.id,
        action="commitment_updated",
        summary=f"Updated commitment status to '{item.status}'.",
        before_json=before,
        after_json={"status": item.status},
        request=request,
    )
    db.commit()
    db.refresh(item)
    return _serialize_commitment(db, item)
