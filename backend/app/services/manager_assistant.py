"""Conversational AI Manager Assistant backed strictly by validated, parameterized ORM queries.

ZERO arbitrary SQL execution — intents route to controlled Python query helpers scoped by org_id.
"""

import json
import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timezone import today_local
from app.db.models import Commitment, Customer, User, VisitRecord
from app.services.ai.openai_client import OpenAIService
from app.services.ai.prompts import MANAGER_ASSISTANT_SYSTEM_PROMPT
from app.services.analytics import (
    compute_daily_business_summary,
    compute_employee_performance,
    get_confirmed_orders_in_range,
    get_follow_ups_due,
    get_incomplete_reports,
    get_payment_commitments,
    get_unvisited_customers,
)

logger = logging.getLogger(__name__)


def _classify_intent(question: str, previous_intent: str | None = None) -> str:
    q = (question or "").strip().lower()
    if any(k in q for k in ["not been visited", "haven't been visited", "havent been visited", "unvisited", "inactive customer", "no recent visit"]):
        return "unvisited_customers"
    if any(k in q for k in ["overdue payment", "late payment", "payment overdue", "pending payment", "payments are overdue", "unpaid"]):
        return "overdue_payments" if "overdue" in q or "late" in q else "all_payments"
    if any(k in q for k in ["order", "carton", "peti", "confirmed order"]):
        return "confirmed_orders"
    if any(k in q for k in ["incomplete report", "pending report", "unconfirmed", "needs review"]):
        return "incomplete_reports"
    if any(k in q for k in ["follow-up", "follow up", "followup"]) and "tomorrow" in q:
        return "followups_tomorrow"
    if any(k in q for k in ["follow-up", "follow up", "followup"]) and "today" in q:
        return "followups_today"
    if any(k in q for k in ["immediate attention", "urgent", "complaint", "escalat", "at risk"]):
        return "attention_needed"
    if any(k in q for k in ["pending commitment", "open commitment", "promise"]):
        return "pending_commitments"
    if any(k in q for k in ["how many", "visits happened today", "visits today", "today's field", "summarize today", "today summary"]):
        return "today_summary"
    if any(k in q for k in ["performance", "employee", "rep", "score", "leaderboard"]):
        return "employee_performance"
    # Support conversational follow-ups ("show more", "who are they?", "break that down")
    if previous_intent and any(k in q for k in ["more", "detail", "who", "which ones", "list them", "explain"]):
        return previous_intent
    return "general_overview"


def _fetch_context_for_intent(
    db: Session,
    *,
    organization_id,
    intent: str,
    question: str,
) -> dict[str, Any]:
    today = today_local()
    tomorrow = today + timedelta(days=1)

    if intent == "today_summary":
        summary = compute_daily_business_summary(db, organization_id, today, today)
        today_visits = db.scalars(
            select(VisitRecord).where(
                VisitRecord.organization_id == organization_id,
                VisitRecord.visit_date == today,
            )
        ).all()
        custs = {c.id: c.name for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()}
        users = {u.id: u.full_name for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()}
        records = [
            {
                "id": str(v.id),
                "visit_id": str(v.id),
                "title": custs.get(v.customer_id, "Unassigned") if v.customer_id else "Unassigned",
                "subtitle": f"{users.get(v.executive_id, 'Unknown')} · {v.visit_category.replace('_', ' ').title()}",
                "status": v.status,
                "date": v.visit_date.isoformat(),
            }
            for v in today_visits
        ]
        return {
            "intent": intent,
            "headline_metrics": [
                {"label": "Visits Today", "value": summary["metrics"]["total_visits"]},
                {"label": "Confirmed Reports", "value": summary["metrics"]["completed_reports"]},
                {"label": "Pending Review", "value": summary["metrics"]["pending_reports"]},
                {"label": "Confirmed Orders", "value": summary["metrics"]["confirmed_orders_count"]},
            ],
            "records": records[:12],
            "chart": {
                "title": "Team Visits Today",
                "type": "bar",
                "xKey": "name",
                "yKey": "visits",
                "data": [
                    {"name": r["employee_name"].split()[0], "visits": r["visits"]}
                    for r in summary["employee_overview"]
                    if r["visits"] > 0
                ],
            }
            if any(r["visits"] > 0 for r in summary["employee_overview"])
            else None,
            "raw_data": summary,
            "fallback_answer": (
                f"Today ({today.isoformat()}) has {summary['metrics']['total_visits']} logged visit(s): "
                f"{summary['metrics']['completed_reports']} confirmed and {summary['metrics']['pending_reports']} pending review. "
                f"{summary['metrics']['confirmed_orders_count']} confirmed order(s) and "
                f"{summary['metrics']['payments_due_today_count']} payment commitment(s) due today."
            ),
        }

    if intent in {"overdue_payments", "all_payments"}:
        rows = get_payment_commitments(
            db, organization_id, only_overdue=(intent == "overdue_payments")
        )
        return {
            "intent": intent,
            "headline_metrics": [
                {"label": "Overdue Payments" if intent == "overdue_payments" else "Open Payments", "value": len(rows)},
            ],
            "records": [
                {
                    "id": r["id"],
                    "visit_id": r["visit_id"],
                    "title": r["customer_name"],
                    "subtitle": f"{r['amount']} · {r['description'][:60]}",
                    "status": r["status"],
                    "date": r["due_date"],
                }
                for r in rows[:15]
            ],
            "chart": None,
            "raw_data": {"payments": rows},
            "fallback_answer": (
                f"Found {len(rows)} {'overdue' if intent == 'overdue_payments' else 'open'} payment commitment(s)."
                if rows
                else f"No {'overdue' if intent == 'overdue_payments' else 'open'} payment commitments found in the database."
            ),
        }

    if intent == "confirmed_orders":
        since = today if "today" in question.lower() else today - timedelta(days=30)
        orders = get_confirmed_orders_in_range(db, organization_id, since, today)
        confirmed = [o for o in orders if o["status"] == "confirmed"]
        total_qty = sum(o["quantity_numeric"] for o in confirmed)
        return {
            "intent": intent,
            "headline_metrics": [
                {"label": "Confirmed Orders", "value": len(confirmed)},
                {"label": "Recorded Units/Cartons", "value": int(total_qty) if total_qty.is_integer() else round(total_qty, 1)},
            ],
            "records": [
                {
                    "id": o["visit_id"],
                    "visit_id": o["visit_id"],
                    "title": f"{o['customer_name']} — {o['quantity']}",
                    "subtitle": f"{o['product']} · Rep: {o['executive_name']}",
                    "status": o["status"],
                    "date": o["delivery_deadline"],
                }
                for o in confirmed[:15]
            ],
            "chart": None,
            "raw_data": {"orders": confirmed},
            "fallback_answer": (
                f"Found {len(confirmed)} confirmed order(s) between {since.isoformat()} and {today.isoformat()} "
                f"totaling {int(total_qty) if total_qty.is_integer() else round(total_qty, 1)} recorded units/cartons."
                if confirmed
                else f"No confirmed orders recorded between {since.isoformat()} and {today.isoformat()}."
            ),
        }

    if intent == "unvisited_customers":
        rows = get_unvisited_customers(db, organization_id, inactive_days=10)
        return {
            "intent": intent,
            "headline_metrics": [
                {"label": "Unvisited (10+ days)", "value": len(rows)},
            ],
            "records": [
                {
                    "id": r["customer_id"],
                    "customer_id": r["customer_id"],
                    "title": r["customer_name"],
                    "subtitle": f"{r['city']} · Owner: {r['assigned_executive']}",
                    "status": "overdue" if r["days_since_visit"] is None or r["days_since_visit"] >= 20 else "pending",
                    "date": r["last_visit_date"],
                }
                for r in rows[:15]
            ],
            "chart": None,
            "raw_data": {"unvisited_customers": rows},
            "fallback_answer": (
                f"{len(rows)} customer(s) have not been visited in the past 10 days."
                if rows
                else "All customers have been visited within the past 10 days."
            ),
        }

    if intent == "incomplete_reports":
        rows = get_incomplete_reports(db, organization_id)
        return {
            "intent": intent,
            "headline_metrics": [{"label": "Incomplete Reports", "value": len(rows)}],
            "records": [
                {
                    "id": r["visit_id"],
                    "visit_id": r["visit_id"],
                    "title": r["customer_name"],
                    "subtitle": f"Executive: {r['executive_name']}" + (f" · Quality {r['quality_score']}/100" if r["quality_score"] is not None else ""),
                    "status": r["status"],
                    "date": r["visit_date"],
                }
                for r in rows[:15]
            ],
            "chart": None,
            "raw_data": {"incomplete_reports": rows},
            "fallback_answer": (
                f"There are {len(rows)} incomplete or unconfirmed visit report(s)."
                if rows
                else "All visit reports are currently confirmed."
            ),
        }

    if intent in {"followups_tomorrow", "followups_today"}:
        target = tomorrow if intent == "followups_tomorrow" else today
        rows = get_follow_ups_due(db, organization_id, target)
        label = "tomorrow" if intent == "followups_tomorrow" else "today"
        return {
            "intent": intent,
            "headline_metrics": [{"label": f"Due {label.title()}", "value": len(rows)}],
            "records": [
                {
                    "id": r["id"],
                    "visit_id": r["visit_id"],
                    "title": r["title"],
                    "subtitle": f"{r['customer_name']} · {r['responsible_person']}",
                    "status": r["priority"],
                    "date": r["due_date"],
                }
                for r in rows[:15]
            ],
            "chart": None,
            "raw_data": {"follow_ups": rows, "target_date": target.isoformat()},
            "fallback_answer": (
                f"There are {len(rows)} follow-up action item(s) due {label} ({target.isoformat()})."
                if rows
                else f"No follow-up action items are due {label} ({target.isoformat()})."
            ),
        }

    if intent == "pending_commitments":
        comms = db.scalars(
            select(Commitment).where(
                Commitment.organization_id == organization_id,
                Commitment.status.in_(["pending", "overdue"]),
            )
        ).all()
        visits = {v.id: v for v in db.scalars(select(VisitRecord).where(VisitRecord.organization_id == organization_id)).all()}
        users = {u.id: u.full_name for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()}
        custs = {c.id: c.name for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()}
        records = [
            {
                "id": str(c.id),
                "visit_id": str(c.visit_id),
                "title": custs.get(c.customer_id, "Unassigned") if c.customer_id else "Unassigned",
                "subtitle": f"{users.get(visits[c.visit_id].executive_id, 'Unknown') if c.visit_id in visits else 'Unknown'} · {c.description[:60]}",
                "status": "overdue" if c.due_date and c.due_date < today else c.status,
                "date": c.due_date.isoformat() if c.due_date else (c.due_date_raw or "Not provided"),
            }
            for c in comms
        ]
        return {
            "intent": intent,
            "headline_metrics": [
                {"label": "Pending Commitments", "value": len(comms)},
                {"label": "Overdue", "value": sum(1 for r in records if r["status"] == "overdue")},
            ],
            "records": records[:15],
            "chart": None,
            "raw_data": {"pending_commitments": records[:25]},
            "fallback_answer": (
                f"Found {len(comms)} open commitment(s) across your field team."
                if comms
                else "There are no pending commitments right now."
            ),
        }

    if intent in {"attention_needed", "general_overview"}:
        summary = compute_daily_business_summary(
            db, organization_id, today - timedelta(days=30), today
        )
        attention_records: list[dict[str, Any]] = []
        for p in summary["overdue_payments"][:5]:
            attention_records.append(
                {
                    "id": p["id"],
                    "visit_id": p["visit_id"],
                    "title": f"{p['customer_name']} (Overdue Payment)",
                    "subtitle": f"{p['amount']} · {p['description'][:55]}",
                    "status": "overdue",
                    "date": p["due_date"],
                }
            )
        for c in summary["complaints"][:5]:
            attention_records.append(
                {
                    "id": c["visit_id"],
                    "visit_id": c["visit_id"],
                    "title": f"{c['customer_name']} (Complaint)",
                    "subtitle": c["complaint"][:80],
                    "status": "urgent",
                    "date": c["visit_date"],
                }
            )
        return {
            "intent": intent,
            "headline_metrics": [
                {"label": "Visits (30d)", "value": summary["metrics"]["total_visits"]},
                {"label": "Overdue Payments", "value": summary["metrics"]["overdue_payments_count"]},
                {"label": "Complaints", "value": summary["metrics"]["complaints_count"]},
                {"label": "Unvisited (10d+)", "value": summary["metrics"]["unvisited_customers_count"]},
            ],
            "records": attention_records[:12],
            "chart": {
                "title": "Team Visits (Last 30 Days)",
                "type": "bar",
                "xKey": "name",
                "yKey": "visits",
                "data": [
                    {"name": r["employee_name"].split()[0], "visits": r["visits"]}
                    for r in summary["employee_overview"]
                ],
            },
            "raw_data": summary,
            "fallback_answer": " • ".join(summary["verified_observations"]),
        }

    # employee_performance
    perf = compute_employee_performance(
        db, organization_id, today - timedelta(days=30), today
    )
    return {
        "intent": intent,
        "headline_metrics": [
            {"label": "Active Reps", "value": len(perf["employees"])},
        ],
        "records": [
            {
                "id": e["employee_id"],
                "title": e["employee_name"],
                "subtitle": f"{e['completed_visits']}/{e['total_visits']} confirmed · Follow-up {e['follow_up_completion_pct']}% · On-time {e['on_time_commitment_pct']}%",
                "status": "confirmed" if e["reliability_score"] >= 80 else "pending",
                "date": f"Score {e['reliability_score']}/100",
            }
            for e in perf["employees"]
        ],
        "chart": {
            "title": "Reliability Score (0–100)",
            "type": "bar",
            "xKey": "name",
            "yKey": "score",
            "data": [
                {"name": e["employee_name"].split()[0], "score": e["reliability_score"]}
                for e in perf["employees"]
            ],
        },
        "raw_data": perf,
        "fallback_answer": (
            f"Tracked {len(perf['employees'])} employee(s) over the past 30 days using Sunao's transparent Reliability Score (consistency, follow-up completion, and on-time commitments)."
        ),
    }


def answer_manager_question(
    db: Session,
    *,
    organization_id,
    question: str,
    history: list[dict[str, str]] | None = None,
    previous_intent: str | None = None,
    ai_service: OpenAIService | None = None,
) -> dict[str, Any]:
    """Answer a manager's question strictly from verified org database rows."""
    intent = _classify_intent(question, previous_intent=previous_intent)
    ctx = _fetch_context_for_intent(
        db, organization_id=organization_id, intent=intent, question=question
    )

    answer_text = ctx["fallback_answer"]
    source_mode = "db_direct"

    settings = get_settings()
    if ai_service is not None or settings.is_llm_configured:
        service = ai_service or OpenAIService()
        try:
            client, model, _ = service._get_llm_client()
            messages: list[dict[str, str]] = [
                {"role": "system", "content": MANAGER_ASSISTANT_SYSTEM_PROMPT}
            ]
            for h in (history or [])[-4:]:
                if h.get("role") in {"user", "assistant"} and h.get("content"):
                    messages.append({"role": h["role"], "content": str(h["content"])[:600]})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Manager Question: {question}\n\n"
                        f"Retrieved Database Records (organization-scoped, factual):\n"
                        f"{json.dumps(ctx['raw_data'], ensure_ascii=False, default=str)[:12000]}"
                    ),
                }
            )
            completion = client.chat.completions.create(
                model=model,
                temperature=0.1,
                messages=messages,
            )
            llm_reply = (completion.choices[0].message.content or "").strip()
            if llm_reply:
                answer_text = llm_reply
                source_mode = "ai_grounded"
        except Exception as exc:
            logger.warning("Manager assistant LLM synthesis fell back to factual DB summary: %s", exc)

    return {
        "answer": answer_text,
        "intent": intent,
        "source_mode": source_mode,
        "headline_metrics": ctx["headline_metrics"],
        "records": ctx["records"],
        "chart": ctx["chart"],
    }
