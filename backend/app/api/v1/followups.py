"""Follow-up message drafting, editing, copy tracking, and explicit authorization."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AINotConfiguredError
from app.core.rate_limit import enforce_ai_rate_limit
from app.db.models import AIReport, Customer, FollowUpMessage, User, VisitRecord
from app.db.session import get_db
from app.schemas.followup import (
    FollowUpAuthorizeRequest,
    FollowUpGenerateRequest,
    FollowUpUpdateRequest,
)
from app.schemas.visit import FollowUpMessageOut
from app.services.ai.openai_client import OpenAIService
from app.services.audit import record_audit_log

router = APIRouter(tags=["Follow-up Messages"])


def _check_visit_access(db: Session, visit_id: uuid.UUID, user: User) -> VisitRecord:
    visit = db.get(VisitRecord, visit_id)
    if not visit or visit.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Visit not found.")
    if user.role == "field_executive" and visit.executive_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied.")
    return visit


@router.post(
    "/visits/{visit_id}/follow-ups/generate",
    response_model=FollowUpMessageOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_follow_up_message(
    visit_id: uuid.UUID,
    payload: FollowUpGenerateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpMessageOut:
    enforce_ai_rate_limit(request, user_key=str(current_user.id))
    if not get_settings().is_llm_configured:
        raise AINotConfiguredError(
            "AI follow-up generation requires OPENAI_API_KEY (or LLM_BASE_URL + LLM_API_KEY + LLM_MODEL)."
        )

    visit = _check_visit_access(db, visit_id, current_user)
    report = db.scalars(
        select(AIReport).where(AIReport.visit_id == visit.id).order_by(AIReport.created_at.desc())
    ).first()
    if not report:
        raise HTTPException(
            status_code=400, detail="Generate or save a visit report before drafting a follow-up."
        )

    cust = db.get(Customer, visit.customer_id) if visit.customer_id else None
    exec_user = db.get(User, visit.executive_id) or current_user
    report_json = report.confirmed_json or report.structured_json

    service = OpenAIService()
    draft = service.generate_follow_up(
        report_json=report_json,
        customer_name=cust.name if cust else (report_json.get("visit_information", {}).get("customer_name") or "Customer"),
        contact_person=cust.contact_person if cust else None,
        executive_name=exec_user.full_name,
        channel=payload.channel,
        language=payload.language,
        tone=payload.tone,
        custom_instruction=payload.custom_instruction,
    )

    msg = FollowUpMessage(
        organization_id=visit.organization_id,
        visit_id=visit.id,
        customer_id=visit.customer_id,
        created_by_id=current_user.id,
        channel=payload.channel,
        language=payload.language,
        tone=payload.tone,
        subject=draft.subject,
        body=draft.body,
        model_name=draft.model_name,
        status="draft",
    )
    db.add(msg)
    db.flush()
    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="follow_up_message",
        entity_id=msg.id,
        action="followup_generated",
        summary=f"Generated {payload.channel} ({payload.language}, {payload.tone}) follow-up draft.",
        after_json={"model": draft.model_name, "safety_note": draft.safety_note},
        request=request,
    )
    db.commit()
    db.refresh(msg)
    return FollowUpMessageOut.model_validate(msg)


@router.post(
    "/visits/{visit_id}/follow-ups/manual",
    response_model=FollowUpMessageOut,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_follow_up(
    visit_id: uuid.UUID,
    payload: FollowUpUpdateRequest,
    channel: str = "whatsapp",
    language: str = "english",
    tone: str = "professional",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpMessageOut:
    visit = _check_visit_access(db, visit_id, current_user)
    msg = FollowUpMessage(
        organization_id=visit.organization_id,
        visit_id=visit.id,
        customer_id=visit.customer_id,
        created_by_id=current_user.id,
        channel=channel if channel in {"whatsapp", "sms", "email"} else "whatsapp",
        language=language if language in {"english", "hindi", "hinglish"} else "english",
        tone=tone if tone in {"professional", "friendly"} else "professional",
        subject=payload.subject,
        body=payload.body.strip(),
        model_name="manual-draft",
        is_user_edited=True,
        status="draft",
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return FollowUpMessageOut.model_validate(msg)


@router.patch("/follow-ups/{followup_id}", response_model=FollowUpMessageOut)
def edit_follow_up(
    followup_id: uuid.UUID,
    payload: FollowUpUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpMessageOut:
    msg = db.get(FollowUpMessage, followup_id)
    if not msg or msg.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Follow-up message not found.")
    _check_visit_access(db, msg.visit_id, current_user)

    msg.subject = payload.subject
    msg.body = payload.body.strip()
    msg.is_user_edited = True
    record_audit_log(
        db,
        organization_id=msg.organization_id,
        actor_user_id=current_user.id,
        entity_type="follow_up_message",
        entity_id=msg.id,
        action="followup_edited",
        summary="Edited follow-up message draft.",
        request=request,
    )
    db.commit()
    db.refresh(msg)
    return FollowUpMessageOut.model_validate(msg)


@router.post("/follow-ups/{followup_id}/mark-copied", response_model=FollowUpMessageOut)
def mark_follow_up_copied(
    followup_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpMessageOut:
    msg = db.get(FollowUpMessage, followup_id)
    if not msg or msg.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Follow-up message not found.")
    _check_visit_access(db, msg.visit_id, current_user)

    msg.copied_at = datetime.now(timezone.utc)
    if msg.status == "draft":
        msg.status = "copied"
    record_audit_log(
        db,
        organization_id=msg.organization_id,
        actor_user_id=current_user.id,
        entity_type="follow_up_message",
        entity_id=msg.id,
        action="followup_copied",
        summary="Copied follow-up message to clipboard.",
        request=request,
    )
    db.commit()
    db.refresh(msg)
    return FollowUpMessageOut.model_validate(msg)


@router.post("/follow-ups/{followup_id}/authorize", response_model=FollowUpMessageOut)
def authorize_follow_up(
    followup_id: uuid.UUID,
    payload: FollowUpAuthorizeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpMessageOut:
    """Explicit human authorization step — platform never auto-sends messages."""
    if not payload.explicit_authorization:
        raise HTTPException(
            status_code=400,
            detail="Explicit user authorization is required before approving a follow-up message.",
        )
    msg = db.get(FollowUpMessage, followup_id)
    if not msg or msg.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Follow-up message not found.")
    _check_visit_access(db, msg.visit_id, current_user)

    msg.authorized_for_use_at = datetime.now(timezone.utc)
    msg.authorized_by_id = current_user.id
    msg.status = "sent_manually" if payload.mark_sent_manually else "authorized"

    record_audit_log(
        db,
        organization_id=msg.organization_id,
        actor_user_id=current_user.id,
        entity_type="follow_up_message",
        entity_id=msg.id,
        action="followup_authorized",
        summary=f"Authorized follow-up message for manual use (status={msg.status}).",
        request=request,
    )
    db.commit()
    db.refresh(msg)
    return FollowUpMessageOut.model_validate(msg)
