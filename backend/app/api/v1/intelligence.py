"""Intelligence APIs: Conversational Manager Assistant, Daily Business Summary & Employee Analytics."""

import json
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.timezone import today_local
from app.db.models import ManagerChatMessage, ManagerChatSession, User
from app.db.session import get_db
from app.services.ai.openai_client import OpenAIService
from app.services.ai.prompts import DAILY_INSIGHTS_SYSTEM_PROMPT
from app.services.ai.validators import extract_json_object
from app.services.analytics import compute_daily_business_summary, compute_employee_performance
from app.services.manager_assistant import answer_manager_question

router = APIRouter(tags=["Intelligence & Analytics"])


class AssistantAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    session_id: uuid.UUID | None = None


@router.get("/assistant/sessions")
def list_chat_sessions(
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(ManagerChatSession)
        .where(
            ManagerChatSession.organization_id == current_user.organization_id,
            ManagerChatSession.user_id == current_user.id,
        )
        .order_by(ManagerChatSession.updated_at.desc())
        .limit(30)
    ).all()
    return [
        {
            "id": str(s.id),
            "title": s.title,
            "created_at": s.created_at.isoformat(),
            "updated_at": s.updated_at.isoformat(),
        }
        for s in rows
    ]


@router.get("/assistant/sessions/{session_id}")
def get_chat_session(
    session_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    session = db.get(ManagerChatSession, session_id)
    if (
        not session
        or session.organization_id != current_user.organization_id
        or session.user_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = db.scalars(
        select(ManagerChatMessage)
        .where(ManagerChatMessage.session_id == session.id)
        .order_by(ManagerChatMessage.created_at.asc())
    ).all()
    return {
        "id": str(session.id),
        "title": session.title,
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "intent": m.intent,
                "source_mode": m.source_mode,
                "data_payload": m.data_payload_json,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


@router.delete("/assistant/sessions/{session_id}")
def delete_chat_session(
    session_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    session = db.get(ManagerChatSession, session_id)
    if (
        not session
        or session.organization_id != current_user.organization_id
        or session.user_id != current_user.id
    ):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(session)
    db.commit()
    return {"deleted": True}


@router.post("/assistant/ask")
def ask_manager_assistant(
    payload: AssistantAskRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    enforce_ai_rate_limit(request, user_key=str(current_user.id))
    session = None
    history: list[dict[str, str]] = []
    previous_intent: str | None = None

    if payload.session_id:
        session = db.get(ManagerChatSession, payload.session_id)
        if (
            not session
            or session.organization_id != current_user.organization_id
            or session.user_id != current_user.id
        ):
            raise HTTPException(status_code=404, detail="Conversation not found.")
        recent = db.scalars(
            select(ManagerChatMessage)
            .where(ManagerChatMessage.session_id == session.id)
            .order_by(ManagerChatMessage.created_at.asc())
        ).all()
        for m in recent[-6:]:
            history.append({"role": m.role, "content": m.content})
            if m.intent:
                previous_intent = m.intent
    else:
        title = payload.question.strip()[:80]
        session = ManagerChatSession(
            organization_id=current_user.organization_id,
            user_id=current_user.id,
            title=title,
        )
        db.add(session)
        db.flush()

    user_msg = ManagerChatMessage(
        organization_id=current_user.organization_id,
        session_id=session.id,
        role="user",
        content=payload.question.strip(),
    )
    db.add(user_msg)
    db.flush()

    result = answer_manager_question(
        db,
        organization_id=current_user.organization_id,
        question=payload.question.strip(),
        history=history,
        previous_intent=previous_intent,
    )

    data_payload = {
        "headline_metrics": result["headline_metrics"],
        "records": result["records"],
        "chart": result["chart"],
    }
    assistant_msg = ManagerChatMessage(
        organization_id=current_user.organization_id,
        session_id=session.id,
        role="assistant",
        content=result["answer"],
        intent=result["intent"],
        source_mode=result["source_mode"],
        data_payload_json=data_payload,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "session_id": str(session.id),
        "session_title": session.title,
        "message": {
            "id": str(assistant_msg.id),
            "role": "assistant",
            "content": assistant_msg.content,
            "intent": assistant_msg.intent,
            "source_mode": assistant_msg.source_mode,
            "data_payload": data_payload,
            "created_at": assistant_msg.created_at.isoformat(),
        },
    }


@router.get("/analytics/daily-summary")
def daily_business_summary(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    use_ai_insights: bool = Query(default=True),
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    local_today = today_local()
    end = date_to or local_today
    start = date_from or end
    if start > end:
        raise HTTPException(status_code=400, detail="date_from must be on or before date_to.")

    summary = compute_daily_business_summary(db, current_user.organization_id, start, end)

    ai_insights = {
        "source_mode": "verified_db",
        "headline": f"Verified field operations summary for {start.isoformat()} to {end.isoformat()}.",
        "observations": summary["verified_observations"],
    }

    if use_ai_insights and get_settings().is_llm_configured:
        try:
            service = OpenAIService()
            client, model, _ = service._get_llm_client()
            completion = client.chat.completions.create(
                model=model,
                temperature=0.1,
                messages=[
                    {"role": "system", "content": DAILY_INSIGHTS_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "date_from": summary["date_from"],
                                "date_to": summary["date_to"],
                                "metrics": summary["metrics"],
                                "verified_observations": summary["verified_observations"],
                            },
                            ensure_ascii=False,
                        ),
                    },
                ],
                response_format={"type": "json_object"},
            )
            parsed = extract_json_object(completion.choices[0].message.content or "")
            if parsed.get("observations") and isinstance(parsed["observations"], list):
                ai_insights = {
                    "source_mode": "ai_generated",
                    "headline": str(parsed.get("headline") or ai_insights["headline"]),
                    "observations": [str(x) for x in parsed["observations"][:6]],
                }
        except Exception:
            # Keep factual deterministic insights seamlessly
            pass

    summary["sunao_insights"] = ai_insights
    return summary


@router.get("/analytics/employees")
def employee_performance_analytics(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    employee_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    local_today = today_local()
    end = date_to or local_today
    start = date_from or (end - timedelta(days=29))
    if start > end:
        raise HTTPException(status_code=400, detail="date_from must be on or before date_to.")
    return compute_employee_performance(
        db, current_user.organization_id, start, end, employee_id=employee_id
    )
