"""Additive Sunao AI extensions: Cross-Visit Reconciliation, Reporting Effort Metrics & Safe Exports."""

import csv
import io
import json
import statistics
import uuid
from datetime import datetime, timezone
from typing import Any, Literal, Protocol

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.models import (
    AIReport,
    ActionItem,
    AudioRecording,
    Commitment,
    Customer,
    FollowUpMessage,
    Organization,
    Transcription,
    User,
    VisitRecord,
)
from app.db.session import get_db
from app.services.audit import record_audit_log
from app.services.reconciliation import (
    apply_reconciliation_decisions,
    build_reconciliation_proposals,
)

router = APIRouter(tags=["Reconciliation, Effort Metrics & Exports"])


# --- Phase 4: Cross-Visit Record Reconciliation ---


class ReconciliationDecision(BaseModel):
    id: str | None = None
    operation: Literal[
        "fulfill_commitment",
        "partial_payment",
        "reschedule_deadline",
        "cancel_commitment",
        "flag_ambiguous",
        "leave_unchanged",
    ]
    entity_id: uuid.UUID
    related_task_id: uuid.UUID | None = None
    amount_or_quantity: str | None = None
    new_amount_or_quantity: str | None = None
    received_amount: float | None = None
    new_due_date: str | None = None
    expected_status: str | None = None
    expected_amount_paise: int | None = None


class ReconciliationApplyRequest(BaseModel):
    decisions: list[ReconciliationDecision] = Field(default_factory=list)


def _get_accessible_visit(db: Session, visit_id: uuid.UUID, user: User) -> VisitRecord:
    visit = db.get(VisitRecord, visit_id)
    if not visit or visit.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Visit record not found.")
    if user.role == "field_executive" and visit.executive_id != user.id:
        raise HTTPException(status_code=403, detail="You do not have access to this visit.")
    return visit


@router.get("/visits/{visit_id}/reconciliation-proposals")
def get_reconciliation_proposals(
    visit_id: uuid.UUID,
    customer_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Read-only cross-visit check comparing current report against prior open commitments."""
    visit = _get_accessible_visit(db, visit_id, current_user)
    return build_reconciliation_proposals(db, visit=visit, customer_id=customer_id)


@router.post("/visits/{visit_id}/reconciliation-apply")
def apply_reconciliation(
    visit_id: uuid.UUID,
    payload: ReconciliationApplyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Transactionally apply ONLY server-verified, idempotent reconciliation decisions."""
    visit = _get_accessible_visit(db, visit_id, current_user)
    result = apply_reconciliation_decisions(
        db,
        visit=visit,
        actor_user_id=current_user.id,
        decisions=[d.model_dump(mode="json") for d in payload.decisions],
        auto_commit=False,
    )
    if result["rejected"]:
        db.rollback()
        first_err = result["rejected"][0]
        raise HTTPException(
            status_code=409 if first_err.get("stale") else 400,
            detail=f"Reconciliation validation failed: {first_err['reason']}",
        )
    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="visit",
        entity_id=visit.id,
        action="reconciliation_batch_applied",
        summary=(
            f"Applied {result['applied_count']} reconciliation decision(s) "
            f"({len(result['idempotent_skipped'])} idempotent replay(s) skipped)."
        ),
        after_json={
            "applied_count": result["applied_count"],
            "idempotent_skipped": len(result["idempotent_skipped"]),
        },
        request=request,
    )
    db.commit()
    return result


# --- Phase 8: Reporting Effort Reduction Metrics (Privacy-Conscious) ---


class EffortBaselineRequest(BaseModel):
    manual_baseline_minutes: float = Field(gt=0, le=180)
    baseline_notes: str = Field(default="", max_length=240)


@router.put("/analytics/effort-baseline")
def set_effort_baseline(
    payload: EffortBaselineRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")
    settings = dict(org.settings_json or {})
    settings["manual_baseline_minutes"] = round(payload.manual_baseline_minutes, 2)
    settings["manual_baseline_notes"] = payload.baseline_notes.strip()
    org.settings_json = settings
    record_audit_log(
        db,
        organization_id=org.id,
        actor_user_id=current_user.id,
        entity_type="organization",
        entity_id=org.id,
        action="effort_baseline_updated",
        summary=f"Set measured manual reporting baseline to {payload.manual_baseline_minutes} min/report.",
        request=request,
    )
    db.commit()
    return {
        "manual_baseline_minutes": settings["manual_baseline_minutes"],
        "baseline_notes": settings["manual_baseline_notes"],
    }


def _delta_seconds(end: datetime | None, start: datetime | None) -> float | None:
    """Safely subtract SQLite naive UTC datetimes and timezone-aware datetimes."""
    if end is None or start is None:
        return None
    end_utc = end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end.astimezone(timezone.utc)
    start_utc = start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start.astimezone(timezone.utc)
    return (end_utc - start_utc).total_seconds()


@router.get("/analytics/effort-metrics")
def get_effort_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compute measured Sunao reporting durations (NO silent exclusions) vs optional measured baseline."""
    org = db.get(Organization, current_user.organization_id)
    org_settings = (org.settings_json or {}) if org else {}
    baseline_raw = org_settings.get("manual_baseline_minutes")
    baseline_min = float(baseline_raw) if isinstance(baseline_raw, (int, float)) and baseline_raw > 0 else None

    visit_stmt = select(VisitRecord).where(
        VisitRecord.organization_id == current_user.organization_id,
        VisitRecord.status == "confirmed",
    )
    if current_user.role == "field_executive":
        visit_stmt = visit_stmt.where(VisitRecord.executive_id == current_user.id)
    visits = db.scalars(visit_stmt).all()

    voice_secs: list[float] = []
    voice_exact_count = 0
    ai_secs: list[float] = []
    review_secs: list[float] = []
    review_exact_count = 0
    active_mins: list[float] = []
    total_mins: list[float] = []
    edited_reports = 0

    for v in visits:
        rec = db.scalars(
            select(AudioRecording)
            .where(AudioRecording.visit_id == v.id)
            .order_by(AudioRecording.created_at.desc())
        ).first()
        rep = db.scalars(
            select(AIReport)
            .where(AIReport.visit_id == v.id)
            .order_by(AIReport.created_at.desc())
        ).first()

        # Recording duration (prefer explicit start/completed timestamps for exact timing)
        v_rec_sec: float | None = None
        if v.recording_started_at and v.recording_completed_at:
            d = _delta_seconds(v.recording_completed_at, v.recording_started_at)
            if d is not None and d >= 0:
                v_rec_sec = d
                voice_exact_count += 1
        elif rec and rec.duration_seconds and rec.duration_seconds > 0:
            v_rec_sec = float(rec.duration_seconds)
        if v_rec_sec is not None:
            voice_secs.append(v_rec_sec)

        if rep and rep.is_user_edited:
            edited_reports += 1

        # Background AI processing (prefer measured processing_duration_ms; NO arbitrary upper cutoff)
        if rep and rep.processing_duration_ms is not None and rep.processing_duration_ms >= 0:
            ai_secs.append(rep.processing_duration_ms / 1000.0)
        elif rep and rep.created_at and v.created_at:
            ai_delta = _delta_seconds(rep.created_at, v.created_at)
            if ai_delta is not None and ai_delta >= 0:
                ai_secs.append(ai_delta)

        # Active employee review time (prefer explicit review_started_at -> confirmed_at)
        v_rev_sec: float | None = None
        if v.review_started_at and v.confirmed_at:
            rev_delta = _delta_seconds(v.confirmed_at, v.review_started_at)
            if rev_delta is not None and rev_delta >= 0:
                v_rev_sec = rev_delta
                review_exact_count += 1
        elif rep and v.confirmed_at and rep.created_at:
            rev_delta = _delta_seconds(v.confirmed_at, rep.created_at)
            if rev_delta is not None and rev_delta >= 0:
                v_rev_sec = rev_delta
        if v_rev_sec is not None:
            review_secs.append(v_rev_sec)

        # Active employee effort = recording + review
        if v_rec_sec is not None or v_rev_sec is not None:
            active_mins.append(((v_rec_sec or 0.0) + (v_rev_sec or 0.0)) / 60.0)

        # Total wall-clock elapsed time (include ALL confirmed reports, even long-duration ones!)
        if v.confirmed_at and v.created_at:
            tot_sec = _delta_seconds(v.confirmed_at, v.created_at)
            if tot_sec is not None and tot_sec >= 0:
                total_mins.append(tot_sec / 60.0)

    def _avg(vals: list[float], nd: int = 1) -> float | None:
        return round(sum(vals) / len(vals), nd) if vals else None

    def _med(vals: list[float], nd: int = 1) -> float | None:
        return round(float(statistics.median(vals)), nd) if vals else None

    avg_voice_sec = _avg(voice_secs, 1)
    avg_ai_sec = _avg(ai_secs, 1)
    avg_review_sec = _avg(review_secs, 1)
    avg_active_min = _avg(active_mins, 2)
    avg_total_min = _avg(total_mins, 2)

    time_saved_min = None
    pct_saved = None
    comparison_basis = avg_active_min if avg_active_min is not None else avg_total_min
    if baseline_min is not None and comparison_basis is not None:
        time_saved_min = round(baseline_min - comparison_basis, 2)
        pct_saved = round((time_saved_min / baseline_min) * 100.0, 1)

    return {
        "confirmed_reports_count": len(visits),
        "measurement_kind": "measured",
        "long_duration_reports_included": True,
        "sample_sizes": {
            "voice_duration": len(voice_secs),
            "ai_processing": len(ai_secs),
            "employee_review": len(review_secs),
            "active_employee_effort": len(active_mins),
            "total_elapsed": len(total_mins),
        },
        "metric_accuracy": {
            "voice_duration": "exact" if voice_secs and voice_exact_count == len(voice_secs) else ("mixed" if voice_exact_count > 0 else "approximate"),
            "employee_review": "exact" if review_secs and review_exact_count == len(review_secs) else ("mixed" if review_exact_count > 0 else "approximate"),
        },
        "avg_voice_duration_seconds": avg_voice_sec,
        "avg_ai_processing_seconds": avg_ai_sec,
        "avg_employee_review_seconds": avg_review_sec,
        "avg_active_employee_minutes": avg_active_min,
        "median_active_employee_minutes": _med(active_mins, 2),
        "avg_total_sunao_minutes": avg_total_min,
        "median_total_sunao_minutes": _med(total_mins, 2),
        "reports_with_user_edits": edited_reports,
        "manual_baseline_minutes": baseline_min,
        "manual_baseline_notes": org_settings.get("manual_baseline_notes") or "",
        "time_saved_minutes_per_report": time_saved_min,
        "percentage_time_saved": pct_saved,
        "savings_compared_against": "active_employee_effort" if avg_active_min is not None else "total_elapsed",
        "note": (
            "Set a measured manual-reporting baseline to calculate real time savings. "
            "Sunao never fabricates manual baseline figures."
            if baseline_min is None
            else "Savings computed strictly from measured manual baseline minus measured active employee effort (recording + review). All confirmed reports are included without silent exclusions."
        ),
    }


# --- Phase 9: CRM Export Compatibility & Minimal Future Adapter Interface ---


class CRMAdapter(Protocol):
    """Minimal adapter contract for future external CRM integrations (none active by default)."""

    name: str

    def format_visit_record(self, visit_bundle: dict[str, Any]) -> dict[str, Any]: ...


@router.get("/exports/visits")
def export_visits(
    format: Literal["csv", "json"] = Query(default="json"),
    confirmed_only: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export tenant-scoped visit records, reports, tasks, commitments & follow-ups as CSV or JSON."""
    stmt = select(VisitRecord).where(VisitRecord.organization_id == current_user.organization_id)
    if current_user.role == "field_executive":
        stmt = stmt.where(VisitRecord.executive_id == current_user.id)
    if confirmed_only:
        stmt = stmt.where(VisitRecord.status == "confirmed")
    visits = db.scalars(stmt.order_by(VisitRecord.visit_date.desc())).all()

    customers = {
        c.id: c
        for c in db.scalars(
            select(Customer).where(Customer.organization_id == current_user.organization_id)
        ).all()
    }
    users = {
        u.id: u.full_name
        for u in db.scalars(
            select(User).where(User.organization_id == current_user.organization_id)
        ).all()
    }

    bundles: list[dict[str, Any]] = []
    for v in visits:
        cust = customers.get(v.customer_id) if v.customer_id else None
        rep = db.scalars(
            select(AIReport).where(AIReport.visit_id == v.id).order_by(AIReport.created_at.desc())
        ).first()
        trans = db.scalars(
            select(Transcription)
            .where(Transcription.visit_id == v.id)
            .order_by(Transcription.created_at.desc())
        ).first()
        actions = db.scalars(select(ActionItem).where(ActionItem.visit_id == v.id)).all()
        comms = db.scalars(select(Commitment).where(Commitment.visit_id == v.id)).all()
        followups = db.scalars(
            select(FollowUpMessage).where(FollowUpMessage.visit_id == v.id)
        ).all()
        report_data = (rep.confirmed_json or rep.structured_json) if rep else {}
        bundles.append(
            {
                "visit_id": str(v.id),
                "visit_date": v.visit_date.isoformat(),
                "visit_time": v.visit_time,
                "category": v.visit_category,
                "status": v.status,
                "source_type": v.source_type,
                "executive_name": users.get(v.executive_id, "Unknown"),
                "customer_name": cust.name if cust else None,
                "customer_type": cust.customer_type if cust else None,
                "customer_city": cust.city if cust else None,
                "location": v.location_text,
                "report_source_mode": rep.source_mode if rep else None,
                "schema_version": rep.schema_version if rep else None,
                "summary": ((report_data.get("visit_summary") or {}).get("summary") or ""),
                "industry_details": report_data.get("industry_details"),
                "orders": report_data.get("orders") or [],
                "payment_details": report_data.get("payment_details") or [],
                "transcript": trans.effective_text if trans else None,
                "action_items": [
                    {
                        "title": a.title,
                        "status": a.status,
                        "priority": a.priority,
                        "due_date": a.due_date.isoformat() if a.due_date else None,
                        "responsible_person": a.responsible_person,
                    }
                    for a in actions
                ],
                "commitments": [
                    {
                        "owner_type": c.owner_type,
                        "type": c.commitment_type,
                        "description": c.description,
                        "amount_or_quantity": c.amount_or_quantity,
                        "status": c.status,
                        "due_date": c.due_date.isoformat() if c.due_date else None,
                    }
                    for c in comms
                ],
                "follow_ups": [
                    {
                        "channel": f.channel,
                        "language": f.language,
                        "status": f.status,
                        "body": f.body,
                    }
                    for f in followups
                ],
            }
        )

    if format == "json":
        payload = json.dumps(
            {
                "exported_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                "confirmed_only": confirmed_only,
                "count": len(bundles),
                "visits": bundles,
            },
            ensure_ascii=False,
            indent=2,
        )
        return Response(
            content=payload,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="sunao_visits_export.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "visit_id",
            "visit_date",
            "category",
            "status",
            "executive_name",
            "customer_name",
            "customer_type",
            "location",
            "report_source_mode",
            "summary",
            "action_items_count",
            "commitments_count",
            "orders_json",
            "payments_json",
            "industry_details_json",
        ]
    )
    for b in bundles:
        writer.writerow(
            [
                b["visit_id"],
                b["visit_date"],
                b["category"],
                b["status"],
                b["executive_name"],
                b["customer_name"] or "",
                b["customer_type"] or "",
                b["location"] or "",
                b["report_source_mode"] or "",
                b["summary"],
                len(b["action_items"]),
                len(b["commitments"]),
                json.dumps(b["orders"], ensure_ascii=False),
                json.dumps(b["payment_details"], ensure_ascii=False),
                json.dumps(b["industry_details"], ensure_ascii=False) if b["industry_details"] else "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sunao_visits_export.csv"'},
    )
