"""Isolated Hackathon Demo Mode endpoints (never touch real organizations)."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import create_token
from app.db.models import Organization, User
from app.db.session import get_db
from app.schemas.auth import AuthResponse, UserSummary
from app.services.demo_service import DEMO_ORG_SLUG, reset_and_populate_demo_org

router = APIRouter(prefix="/demo", tags=["Hackathon Demo Mode"])


class DemoEnterRequest(BaseModel):
    role: Literal["manager", "field_executive", "admin"] = "manager"


def _ensure_demo_enabled() -> None:
    settings = get_settings()
    if settings.APP_ENV == "production" and not settings.ENABLE_DEMO_SEED_HINTS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo mode is disabled in production.",
        )


@router.get("/status")
def demo_status(db: Session = Depends(get_db)) -> dict[str, object]:
    settings = get_settings()
    org = db.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    return {
        "enabled": settings.APP_ENV != "production" or settings.ENABLE_DEMO_SEED_HINTS,
        "initialized": org is not None,
        "organization_name": org.name if org else "Sunao Demo Enterprises (Hackathon Sandbox)",
    }


@router.post("/enter", response_model=AuthResponse)
def enter_demo_mode(
    payload: DemoEnterRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """One-click login into the isolated Hackathon Demo org (auto-initializes if missing)."""
    _ensure_demo_enabled()
    org = db.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if not org:
        org = reset_and_populate_demo_org(db)

    email_map = {
        "admin": "demo.admin@sunao.ai",
        "manager": "demo.manager@sunao.ai",
        "field_executive": "demo.ravi@sunao.ai",
    }
    user = db.scalar(
        select(User).where(
            User.organization_id == org.id,
            User.email == email_map[payload.role],
        )
    )
    if not user:
        org = reset_and_populate_demo_org(db)
        user = db.scalar(
            select(User).where(User.organization_id == org.id, User.email == email_map[payload.role])
        )
    if not user:
        raise HTTPException(status_code=500, detail="Demo account unavailable.")

    settings = get_settings()
    return AuthResponse(
        access_token=create_token(
            subject=user.id, organization_id=org.id, role=user.role, token_type="access"
        ),
        refresh_token=create_token(
            subject=user.id, organization_id=org.id, role=user.role, token_type="refresh"
        ),
        user=UserSummary.model_validate(user),
        organization_name=org.name,
        is_demo=True,
        ai_configured=settings.is_ai_configured,
    )


@router.post("/reset")
def reset_demo_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Safely reset ONLY the isolated demo organization (blocked for real orgs)."""
    org = db.get(Organization, current_user.organization_id)
    if not org or not org.is_demo or org.slug != DEMO_ORG_SLUG:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo reset is strictly restricted to the isolated Hackathon Demo organization.",
        )
    reset_and_populate_demo_org(db)
    return {"status": "reset", "message": "Demo sandbox reset to fresh sample data (5 employees, 22 customers)."}
