"""Organization settings, teams, and RBAC user management."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.security import hash_password
from app.db.models import Organization, Team, User
from app.db.session import get_db
from app.schemas.auth import UserSummary
from app.schemas.org import (
    OrganizationOut,
    OrganizationUpdate,
    TeamCreate,
    TeamOut,
    UserCreate,
    UserUpdate,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/org", tags=["Organization"])


@router.get("", response_model=OrganizationOut)
def get_organization(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")
    return OrganizationOut.model_validate(org)


@router.patch("", response_model=OrganizationOut)
def update_organization(
    payload: OrganizationUpdate,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")

    before = {
        "name": org.name,
        "industry": org.industry,
        "audio_retention_days": org.audio_retention_days,
        "transcript_retention_days": org.transcript_retention_days,
    }
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(org, field, value)

    record_audit_log(
        db,
        organization_id=org.id,
        actor_user_id=current_user.id,
        entity_type="organization",
        entity_id=org.id,
        action="organization_updated",
        summary="Updated organization settings and data-retention policy.",
        before_json=before,
        after_json=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.commit()
    db.refresh(org)
    return OrganizationOut.model_validate(org)


@router.get("/teams", response_model=list[TeamOut])
def list_teams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TeamOut]:
    teams = db.scalars(
        select(Team)
        .where(Team.organization_id == current_user.organization_id)
        .order_by(Team.name)
    ).all()
    return [TeamOut.model_validate(t) for t in teams]


@router.post("/teams", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(
    payload: TeamCreate,
    request: Request,
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> TeamOut:
    existing = db.scalar(
        select(Team).where(
            Team.organization_id == current_user.organization_id,
            Team.name == payload.name.strip(),
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="A team with this name already exists.")

    if payload.manager_id:
        mgr = db.get(User, payload.manager_id)
        if not mgr or mgr.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Manager user not found in organization.")

    team = Team(
        organization_id=current_user.organization_id,
        name=payload.name.strip(),
        region=payload.region.strip(),
        manager_id=payload.manager_id,
    )
    db.add(team)
    db.flush()
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="team",
        entity_id=team.id,
        action="team_created",
        summary=f"Created team '{team.name}'.",
        request=request,
    )
    db.commit()
    db.refresh(team)
    return TeamOut.model_validate(team)


@router.get("/users", response_model=list[UserSummary])
def list_users(
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> list[UserSummary]:
    users = db.scalars(
        select(User)
        .where(User.organization_id == current_user.organization_id)
        .order_by(User.full_name)
    ).all()
    return [UserSummary.model_validate(u) for u in users]


@router.post("/users", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> UserSummary:
    email_norm = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email_norm)):
        raise HTTPException(status_code=409, detail="Email is already registered.")

    if payload.team_id:
        team = db.get(Team, payload.team_id)
        if not team or team.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Team not found in organization.")

    user = User(
        organization_id=current_user.organization_id,
        team_id=payload.team_id,
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        phone=payload.phone,
        preferred_language=payload.preferred_language,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="user",
        entity_id=user.id,
        action="user_created",
        summary=f"Created user '{user.email}' with role '{user.role}'.",
        request=request,
    )
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserSummary)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> UserSummary:
    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="User not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "team_id" in updates and updates["team_id"] is not None:
        team = db.get(Team, updates["team_id"])
        if not team or team.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Team not found in organization.")

    before = {"role": user.role, "is_active": user.is_active, "team_id": str(user.team_id)}
    for field, value in updates.items():
        setattr(user, field, value)

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="user",
        entity_id=user.id,
        action="user_updated",
        summary=f"Updated user '{user.email}'.",
        before_json=before,
        after_json={k: str(v) if isinstance(v, uuid.UUID) else v for k, v in updates.items()},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)
