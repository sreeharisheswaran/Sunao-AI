"""Authentication endpoints: register, login, token refresh, and profile."""

import re
import uuid
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import enforce_auth_rate_limit
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.models import Organization, Team, User
from app.db.session import get_db
from app.schemas.auth import AuthResponse, LoginRequest, RefreshRequest, RegisterRequest, UserSummary
from app.services.audit import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:90] or "organization"
    return f"{base}-{uuid.uuid4().hex[:6]}"


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthResponse:
    enforce_auth_rate_limit(request)
    settings = get_settings()

    email_norm = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == email_norm))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    org = Organization(
        name=payload.organization_name.strip(),
        slug=_slugify(payload.organization_name),
        industry=payload.industry.strip() or "fmcg",
        audio_retention_days=settings.DEFAULT_AUDIO_RETENTION_DAYS,
        transcript_retention_days=settings.DEFAULT_TRANSCRIPT_RETENTION_DAYS,
    )
    db.add(org)
    db.flush()

    default_team = Team(organization_id=org.id, name="Field Team", region="General")
    db.add(default_team)
    db.flush()

    user = User(
        organization_id=org.id,
        team_id=default_team.id,
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="admin",
        phone=payload.phone,
        preferred_language=payload.preferred_language,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    default_team.manager_id = user.id

    record_audit_log(
        db,
        organization_id=org.id,
        actor_user_id=user.id,
        entity_type="organization",
        entity_id=org.id,
        action="organization_registered",
        summary=f"Registered organization '{org.name}' and admin account '{user.email}'.",
        request=request,
    )
    db.commit()
    db.refresh(user)

    return AuthResponse(
        access_token=create_token(
            subject=user.id, organization_id=org.id, role=user.role, token_type="access"
        ),
        refresh_token=create_token(
            subject=user.id, organization_id=org.id, role=user.role, token_type="refresh"
        ),
        user=UserSummary.model_validate(user),
        organization_name=org.name,
        ai_configured=settings.is_ai_configured,
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthResponse:
    enforce_auth_rate_limit(request)
    settings = get_settings()

    email_norm = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email_norm))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact your administrator.",
        )

    org = db.get(Organization, user.organization_id)
    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        action="user_login",
        summary=f"User {user.email} signed in.",
        request=request,
    )
    db.commit()
    db.refresh(user)

    return AuthResponse(
        access_token=create_token(
            subject=user.id,
            organization_id=user.organization_id,
            role=user.role,
            token_type="access",
        ),
        refresh_token=create_token(
            subject=user.id,
            organization_id=user.organization_id,
            role=user.role,
            token_type="refresh",
        ),
        user=UserSummary.model_validate(user),
        organization_name=org.name if org else "Organization",
        is_demo=bool(org.is_demo) if org else False,
        ai_configured=settings.is_ai_configured,
    )


@router.post("/refresh", response_model=AuthResponse)
def refresh_tokens(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    settings = get_settings()
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = uuid.UUID(str(decoded["sub"]))
        org_id = uuid.UUID(str(decoded["org_id"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    user = db.get(User, user_id)
    if not user or not user.is_active or user.organization_id != org_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or invalid.",
        )
    org = db.get(Organization, org_id)

    return AuthResponse(
        access_token=create_token(
            subject=user.id, organization_id=org_id, role=user.role, token_type="access"
        ),
        refresh_token=create_token(
            subject=user.id, organization_id=org_id, role=user.role, token_type="refresh"
        ),
        user=UserSummary.model_validate(user),
        organization_name=org.name if org else "Organization",
        is_demo=bool(org.is_demo) if org else False,
        ai_configured=settings.is_ai_configured,
    )


@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    settings = get_settings()
    org = db.get(Organization, current_user.organization_id)
    return {
        "user": UserSummary.model_validate(current_user),
        "organization_name": org.name if org else "Organization",
        "is_demo": bool(org.is_demo) if org else False,
        "ai_configured": settings.is_ai_configured,
    }
