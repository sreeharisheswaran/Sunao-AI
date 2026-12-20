"""Customer CRUD, locations, visit history, and fuzzy name matching."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import Commitment, Customer, CustomerLocation, User, VisitRecord
from app.db.session import get_db
from app.schemas.customer import (
    CustomerCreate,
    CustomerLocationCreate,
    CustomerLocationOut,
    CustomerMatchResponse,
    CustomerOut,
    CustomerUpdate,
)
from app.services.audit import record_audit_log
from app.services.customer_matching import match_customers, normalize_customer_name

router = APIRouter(prefix="/customers", tags=["Customers"])


def _enrich_customer(db: Session, cust: Customer) -> CustomerOut:
    visit_count = (
        db.scalar(
            select(func.count(VisitRecord.id)).where(
                VisitRecord.organization_id == cust.organization_id,
                VisitRecord.customer_id == cust.id,
            )
        )
        or 0
    )
    open_commitments = (
        db.scalar(
            select(func.count(Commitment.id)).where(
                Commitment.organization_id == cust.organization_id,
                Commitment.customer_id == cust.id,
                Commitment.status.in_(["pending", "overdue"]),
            )
        )
        or 0
    )
    out = CustomerOut.model_validate(cust)
    out.visit_count = int(visit_count)
    out.open_commitments_count = int(open_commitments)
    return out


@router.get("/match", response_model=CustomerMatchResponse)
def match_customer_name(
    q: str = Query(..., min_length=1, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomerMatchResponse:
    return match_customers(db, organization_id=current_user.organization_id, query=q)


@router.get("", response_model=list[CustomerOut])
def list_customers(
    q: str | None = Query(default=None, max_length=200),
    customer_type: str | None = Query(default=None, max_length=40),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CustomerOut]:
    stmt = select(Customer).where(Customer.organization_id == current_user.organization_id)
    if customer_type:
        stmt = stmt.where(Customer.customer_type == customer_type)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Customer.name).like(like),
                func.lower(func.coalesce(Customer.contact_person, "")).like(like),
                func.lower(func.coalesce(Customer.city, "")).like(like),
            )
        )
    customers = db.scalars(stmt.order_by(Customer.name)).all()
    return [_enrich_customer(db, c) for c in customers]


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomerOut:
    customer = Customer(
        organization_id=current_user.organization_id,
        team_id=payload.team_id or current_user.team_id,
        assigned_executive_id=payload.assigned_executive_id or current_user.id,
        name=payload.name.strip(),
        normalized_name=normalize_customer_name(payload.name),
        customer_type=payload.customer_type,
        contact_person=payload.contact_person,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        city=payload.city,
        notes=payload.notes,
    )
    db.add(customer)
    db.flush()

    if payload.address:
        db.add(
            CustomerLocation(
                organization_id=current_user.organization_id,
                customer_id=customer.id,
                label="Primary Location",
                address=payload.address,
                city=payload.city,
                is_primary=True,
            )
        )

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="customer",
        entity_id=customer.id,
        action="customer_created",
        summary=f"Created customer '{customer.name}'.",
        after_json={"name": customer.name, "customer_type": customer.customer_type},
        request=request,
    )
    db.commit()
    db.refresh(customer)
    return _enrich_customer(db, customer)


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(
    customer_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomerOut:
    cust = db.get(Customer, customer_id)
    if not cust or cust.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Customer not found.")
    return _enrich_customer(db, cust)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomerOut:
    cust = db.get(Customer, customer_id)
    if not cust or cust.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Customer not found.")

    updates = payload.model_dump(exclude_unset=True)
    before = {"name": cust.name, "phone": cust.phone, "city": cust.city}
    for field, value in updates.items():
        setattr(cust, field, value)
    if "name" in updates and updates["name"]:
        cust.normalized_name = normalize_customer_name(updates["name"])

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="customer",
        entity_id=cust.id,
        action="customer_updated",
        summary=f"Updated customer '{cust.name}'.",
        before_json=before,
        after_json={k: str(v) if isinstance(v, uuid.UUID) else v for k, v in updates.items()},
        request=request,
    )
    db.commit()
    db.refresh(cust)
    return _enrich_customer(db, cust)


@router.post(
    "/{customer_id}/locations",
    response_model=CustomerLocationOut,
    status_code=status.HTTP_201_CREATED,
)
def add_customer_location(
    customer_id: uuid.UUID,
    payload: CustomerLocationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomerLocationOut:
    cust = db.get(Customer, customer_id)
    if not cust or cust.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Customer not found.")

    if payload.is_primary:
        for loc in cust.locations:
            loc.is_primary = False

    loc = CustomerLocation(
        organization_id=current_user.organization_id,
        customer_id=cust.id,
        label=payload.label,
        address=payload.address,
        city=payload.city,
        state=payload.state,
        postal_code=payload.postal_code,
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_primary=payload.is_primary,
    )
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return CustomerLocationOut.model_validate(loc)
