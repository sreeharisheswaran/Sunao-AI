"""Deterministic, tenant-scoped analytics engine powering Summary, Performance & Manager Assistant."""

import re
import uuid
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import today_local
from app.db.models import (
    AIReport,
    ActionItem,
    Commitment,
    Customer,
    Team,
    User,
    VisitRecord,
)

_QTY_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def _extract_leading_number(text: str | None) -> float:
    if not text:
        return 0.0
    m = _QTY_NUM_RE.search(str(text).replace(",", ""))
    return float(m.group(1)) if m else 0.0


def _effective_status(due: date | None, status: str, local_today: date) -> str:
    if status == "pending" and due and due < local_today:
        return "overdue"
    return status


def _latest_reports_map(db: Session, visit_ids: list[uuid.UUID]) -> dict[uuid.UUID, AIReport]:
    if not visit_ids:
        return {}
    rows = db.scalars(
        select(AIReport)
        .where(AIReport.visit_id.in_(visit_ids))
        .order_by(AIReport.created_at.asc())
    ).all()
    latest: dict[uuid.UUID, AIReport] = {}
    for rep in rows:
        latest[rep.visit_id] = rep
    return latest


def get_confirmed_orders_in_range(
    db: Session,
    organization_id: uuid.UUID,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    visits = db.scalars(
        select(VisitRecord).where(
            VisitRecord.organization_id == organization_id,
            VisitRecord.visit_date >= start_date,
            VisitRecord.visit_date <= end_date,
        )
    ).all()
    if not visits:
        return []
    visit_map = {v.id: v for v in visits}
    customers = {
        c.id: c.name
        for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()
    }
    users = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()
    }
    reports = _latest_reports_map(db, list(visit_map.keys()))

    orders_out: list[dict[str, Any]] = []
    for vid, rep in reports.items():
        v = visit_map[vid]
        data = rep.confirmed_json or rep.structured_json or {}
        found_structured = False
        for o in data.get("orders") or []:
            if not isinstance(o, dict):
                continue
            status = str(o.get("status") or "").lower()
            if status in {"confirmed", "pending", "tentative"}:
                found_structured = True
                orders_out.append(
                    {
                        "visit_id": str(vid),
                        "visit_date": v.visit_date.isoformat(),
                        "customer_name": customers.get(v.customer_id, "Unassigned") if v.customer_id else "Unassigned",
                        "executive_name": users.get(v.executive_id, "Unknown"),
                        "product": o.get("product") or "Not provided",
                        "quantity": o.get("quantity") or "Not provided",
                        "quantity_numeric": _extract_leading_number(o.get("quantity")),
                        "estimated_value": o.get("estimated_value") or "Not provided",
                        "status": status,
                        "delivery_deadline": o.get("delivery_deadline_iso") or o.get("delivery_deadline_raw") or "Not provided",
                    }
                )
        # Back-compat for v1.0 reports where confirmed orders live inside commitments
        if not found_structured:
            comms = db.scalars(
                select(Commitment).where(
                    Commitment.visit_id == vid, Commitment.commitment_type == "order"
                )
            ).all()
            for c in comms:
                orders_out.append(
                    {
                        "visit_id": str(vid),
                        "visit_date": v.visit_date.isoformat(),
                        "customer_name": customers.get(v.customer_id, "Unassigned") if v.customer_id else "Unassigned",
                        "executive_name": users.get(v.executive_id, "Unknown"),
                        "product": c.description[:80],
                        "quantity": c.amount_or_quantity or "Not provided",
                        "quantity_numeric": _extract_leading_number(c.amount_or_quantity),
                        "estimated_value": "Not provided",
                        "status": "confirmed" if v.status == "confirmed" else "pending",
                        "delivery_deadline": c.due_date.isoformat() if c.due_date else (c.due_date_raw or "Not provided"),
                    }
                )
    orders_out.sort(key=lambda r: r["visit_date"], reverse=True)
    return orders_out


def get_unvisited_customers(
    db: Session,
    organization_id: uuid.UUID,
    inactive_days: int = 10,
) -> list[dict[str, Any]]:
    local_today = today_local()
    cutoff = local_today - timedelta(days=inactive_days)
    customers = db.scalars(
        select(Customer).where(Customer.organization_id == organization_id)
    ).all()
    visits = db.scalars(
        select(VisitRecord).where(VisitRecord.organization_id == organization_id)
    ).all()
    last_map: dict[uuid.UUID, date] = {}
    for v in visits:
        if v.customer_id:
            if v.customer_id not in last_map or v.visit_date > last_map[v.customer_id]:
                last_map[v.customer_id] = v.visit_date

    users = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()
    }
    out: list[dict[str, Any]] = []
    for c in customers:
        lv = last_map.get(c.id) or c.last_visited_at
        if lv is None or lv < cutoff:
            days_since = (local_today - lv).days if lv else None
            out.append(
                {
                    "customer_id": str(c.id),
                    "customer_name": c.name,
                    "customer_type": c.customer_type,
                    "city": c.city or "—",
                    "assigned_executive": users.get(c.assigned_executive_id, "Unassigned") if c.assigned_executive_id else "Unassigned",
                    "last_visit_date": lv.isoformat() if lv else "Never visited",
                    "days_since_visit": days_since,
                }
            )
    out.sort(key=lambda r: (r["days_since_visit"] is None, -(r["days_since_visit"] or 0)), reverse=False)
    return out


def get_incomplete_reports(db: Session, organization_id: uuid.UUID) -> list[dict[str, Any]]:
    visits = db.scalars(
        select(VisitRecord)
        .where(
            VisitRecord.organization_id == organization_id,
            VisitRecord.status.in_(["draft", "needs_review", "processing", "failed"]),
        )
        .order_by(VisitRecord.visit_date.desc())
    ).all()
    customers = {
        c.id: c.name
        for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()
    }
    users = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()
    }
    reports = _latest_reports_map(db, [v.id for v in visits])
    return [
        {
            "visit_id": str(v.id),
            "visit_date": v.visit_date.isoformat(),
            "customer_name": customers.get(v.customer_id, "Unassigned") if v.customer_id else "Unassigned",
            "executive_name": users.get(v.executive_id, "Unknown"),
            "status": v.status,
            "quality_score": (reports[v.id].quality_check_json or {}).get("score") if v.id in reports else None,
        }
        for v in visits
    ]


def get_payment_commitments(
    db: Session,
    organization_id: uuid.UUID,
    *,
    only_overdue: bool = False,
    due_on: date | None = None,
) -> list[dict[str, Any]]:
    local_today = today_local()
    rows = db.scalars(
        select(Commitment)
        .where(
            Commitment.organization_id == organization_id,
            Commitment.commitment_type == "payment",
            Commitment.status.in_(["pending", "overdue"]),
        )
        .order_by(Commitment.due_date.asc().nulls_last())
    ).all()
    customers = {
        c.id: c.name
        for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()
    }
    visits = {
        v.id: v
        for v in db.scalars(select(VisitRecord).where(VisitRecord.organization_id == organization_id)).all()
    }
    users = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()
    }
    out: list[dict[str, Any]] = []
    for c in rows:
        eff = _effective_status(c.due_date, c.status, local_today)
        if only_overdue and eff != "overdue":
            continue
        if due_on and c.due_date != due_on:
            continue
        v = visits.get(c.visit_id)
        out.append(
            {
                "id": str(c.id),
                "visit_id": str(c.visit_id),
                "customer_name": customers.get(c.customer_id, "Unassigned") if c.customer_id else "Unassigned",
                "executive_name": users.get(v.executive_id, "Unknown") if v else "Unknown",
                "description": c.description,
                "amount": c.amount_or_quantity or "Not provided",
                "due_date": c.due_date.isoformat() if c.due_date else (c.due_date_raw or "Not provided"),
                "status": eff,
                "owner_type": c.owner_type,
            }
        )
    return out


def get_follow_ups_due(
    db: Session,
    organization_id: uuid.UUID,
    target_date: date,
) -> list[dict[str, Any]]:
    local_today = today_local()
    rows = db.scalars(
        select(ActionItem).where(
            ActionItem.organization_id == organization_id,
            ActionItem.due_date == target_date,
            ActionItem.status.in_(["pending", "in_progress", "overdue"]),
        )
    ).all()
    customers = {
        c.id: c.name
        for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()
    }
    return [
        {
            "id": str(a.id),
            "visit_id": str(a.visit_id),
            "customer_name": customers.get(a.customer_id, "Unassigned") if a.customer_id else "Unassigned",
            "title": a.title,
            "responsible_person": a.responsible_person,
            "priority": a.priority,
            "due_date": a.due_date.isoformat() if a.due_date else "—",
            "status": _effective_status(a.due_date, a.status, local_today),
        }
        for a in rows
    ]


def compute_daily_business_summary(
    db: Session,
    organization_id: uuid.UUID,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    local_today = today_local()
    visits = db.scalars(
        select(VisitRecord).where(
            VisitRecord.organization_id == organization_id,
            VisitRecord.visit_date >= start_date,
            VisitRecord.visit_date <= end_date,
        )
    ).all()
    visit_ids = [v.id for v in visits]

    users = {
        u.id: u
        for u in db.scalars(select(User).where(User.organization_id == organization_id)).all()
    }
    customers = {
        c.id: c.name
        for c in db.scalars(select(Customer).where(Customer.organization_id == organization_id)).all()
    }

    completed_reports = sum(1 for v in visits if v.status == "confirmed")
    pending_reports = sum(1 for v in visits if v.status in {"draft", "needs_review", "processing", "failed"})

    orders = get_confirmed_orders_in_range(db, organization_id, start_date, end_date)
    confirmed_orders = [o for o in orders if o["status"] == "confirmed"]
    total_order_units = sum(o["quantity_numeric"] for o in confirmed_orders if o["quantity_numeric"] > 0)

    payments_all = get_payment_commitments(db, organization_id)
    payments_due_today = [p for p in payments_all if p["due_date"] == local_today.isoformat()]
    overdue_payments = [p for p in payments_all if p["status"] == "overdue"]
    upcoming_payments = [
        p
        for p in payments_all
        if p["status"] == "pending" and p["due_date"] != local_today.isoformat()
    ]

    all_actions = db.scalars(
        select(ActionItem).where(ActionItem.organization_id == organization_id)
    ).all()
    pending_follow_ups = sum(
        1 for a in all_actions if _effective_status(a.due_date, a.status, local_today) in {"pending", "in_progress", "overdue"}
    )
    overdue_follow_ups = sum(
        1 for a in all_actions if _effective_status(a.due_date, a.status, local_today) == "overdue"
    )

    reports = _latest_reports_map(db, visit_ids)
    complaints: list[dict[str, str]] = []
    for vid, rep in reports.items():
        v = next((x for x in visits if x.id == vid), None)
        if not v:
            continue
        data = rep.confirmed_json or rep.structured_json or {}
        req = data.get("customer_requirements") or {}
        warn = data.get("important_warnings") or {}
        for txt in (req.get("issues_or_complaints") or []) + (warn.get("unresolved_complaints") or []):
            if txt and txt != "Not provided":
                complaints.append(
                    {
                        "visit_id": str(vid),
                        "customer_name": customers.get(v.customer_id, "Unassigned") if v.customer_id else "Unassigned",
                        "executive_name": users[v.executive_id].full_name if v.executive_id in users else "Unknown",
                        "visit_date": v.visit_date.isoformat(),
                        "complaint": txt,
                    }
                )

    unvisited = get_unvisited_customers(db, organization_id, inactive_days=10)
    incomplete_list = get_incomplete_reports(db, organization_id)

    # Employee activity overview inside selected date range
    emp_stats: dict[uuid.UUID, dict[str, Any]] = defaultdict(
        lambda: {"visits": 0, "confirmed": 0, "incomplete": 0, "orders": 0}
    )
    for v in visits:
        emp_stats[v.executive_id]["visits"] += 1
        if v.status == "confirmed":
            emp_stats[v.executive_id]["confirmed"] += 1
        else:
            emp_stats[v.executive_id]["incomplete"] += 1
    for o in confirmed_orders:
        for uid, u in users.items():
            if u.full_name == o["executive_name"]:
                emp_stats[uid]["orders"] += 1
                break

    employee_overview = [
        {
            "employee_id": str(u.id),
            "employee_name": u.full_name,
            "role": u.role,
            "visits": emp_stats[u.id]["visits"],
            "confirmed_reports": emp_stats[u.id]["confirmed"],
            "incomplete_reports": emp_stats[u.id]["incomplete"],
            "confirmed_orders": emp_stats[u.id]["orders"],
        }
        for u in users.values()
        if u.role in {"field_executive", "manager"} or emp_stats[u.id]["visits"] > 0
    ]
    employee_overview.sort(key=lambda r: r["visits"], reverse=True)

    # Verified deterministic observations (never fabricated!)
    factual_observations: list[str] = []
    if len(payments_due_today) > 0:
        factual_observations.append(
            f"{len(payments_due_today)} payment commitment(s) are due today ({local_today.isoformat()})."
        )
    if len(overdue_payments) > 0:
        factual_observations.append(
            f"{len(overdue_payments)} payment commitment(s) are overdue and need manager follow-up."
        )
    if len(incomplete_list) > 0:
        emps_with_incomplete = len({r["executive_name"] for r in incomplete_list})
        factual_observations.append(
            f"{len(incomplete_list)} report(s) across {emps_with_incomplete} employee(s) are still awaiting confirmation or completion."
        )
    if len(confirmed_orders) > 0:
        qty_note = f" (total recorded qty: {int(total_order_units) if total_order_units.is_integer() else round(total_order_units, 1)} units/cartons)" if total_order_units > 0 else ""
        factual_observations.append(
            f"{len(confirmed_orders)} confirmed order(s) were recorded in this period{qty_note}."
        )
    if len(unvisited) > 0:
        factual_observations.append(
            f"{len(unvisited)} customer(s) have not been visited in the last 10 days (top: {unvisited[0]['customer_name']})."
        )
    if len(complaints) > 0:
        factual_observations.append(
            f"{len(complaints)} customer complaint(s) were reported in this period requiring resolution."
        )
    if not factual_observations:
        factual_observations.append("Operations look clear — no overdue payments, complaints, or incomplete reports detected.")

    return {
        "date_from": start_date.isoformat(),
        "date_to": end_date.isoformat(),
        "metrics": {
            "total_visits": len(visits),
            "completed_reports": completed_reports,
            "pending_reports": pending_reports,
            "confirmed_orders_count": len(confirmed_orders),
            "total_recorded_order_quantity": int(total_order_units) if total_order_units.is_integer() else round(total_order_units, 1),
            "payments_due_today_count": len(payments_due_today),
            "upcoming_payments_count": len(upcoming_payments),
            "overdue_payments_count": len(overdue_payments),
            "pending_follow_ups_count": pending_follow_ups,
            "overdue_follow_ups_count": overdue_follow_ups,
            "complaints_count": len(complaints),
            "unvisited_customers_count": len(unvisited),
        },
        "confirmed_orders": confirmed_orders[:20],
        "payments_due_today": payments_due_today[:15],
        "overdue_payments": overdue_payments[:15],
        "upcoming_payments": upcoming_payments[:15],
        "complaints": complaints[:15],
        "unvisited_customers": unvisited[:12],
        "incomplete_reports": incomplete_list[:12],
        "employee_overview": employee_overview,
        "verified_observations": factual_observations,
    }


def compute_employee_performance(
    db: Session,
    organization_id: uuid.UUID,
    start_date: date,
    end_date: date,
    employee_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    local_today = today_local()
    user_stmt = select(User).where(
        User.organization_id == organization_id,
        User.role.in_(["field_executive", "manager"]),
    )
    if employee_id:
        user_stmt = user_stmt.where(User.id == employee_id)
    users = db.scalars(user_stmt.order_by(User.full_name)).all()
    teams = {
        t.id: t.name
        for t in db.scalars(select(Team).where(Team.organization_id == organization_id)).all()
    }

    visits = db.scalars(
        select(VisitRecord).where(
            VisitRecord.organization_id == organization_id,
            VisitRecord.visit_date >= start_date,
            VisitRecord.visit_date <= end_date,
        )
    ).all()
    visit_ids = [v.id for v in visits]
    visit_exec = {v.id: v.executive_id for v in visits}

    actions = (
        db.scalars(select(ActionItem).where(ActionItem.visit_id.in_(visit_ids))).all()
        if visit_ids
        else []
    )
    commitments = (
        db.scalars(select(Commitment).where(Commitment.visit_id.in_(visit_ids))).all()
        if visit_ids
        else []
    )
    orders = get_confirmed_orders_in_range(db, organization_id, start_date, end_date)
    confirmed_orders_by_name: dict[str, int] = defaultdict(int)
    for o in orders:
        if o["status"] == "confirmed":
            confirmed_orders_by_name[o["executive_name"]] += 1

    employees_out: list[dict[str, Any]] = []
    for u in users:
        u_visits = [v for v in visits if v.executive_id == u.id]
        completed_visits = sum(1 for v in u_visits if v.status == "confirmed")
        total_visits = len(u_visits)
        unique_customers = len({v.customer_id for v in u_visits if v.customer_id})

        u_actions = [a for a in actions if visit_exec.get(a.visit_id) == u.id]
        done_actions = sum(1 for a in u_actions if a.status == "completed")
        overdue_actions = sum(
            1 for a in u_actions if _effective_status(a.due_date, a.status, local_today) == "overdue"
        )

        u_comms = [c for c in commitments if visit_exec.get(c.visit_id) == u.id]
        pending_comms = sum(
            1 for c in u_comms if _effective_status(c.due_date, c.status, local_today) in {"pending", "overdue"}
        )
        overdue_comms = sum(
            1 for c in u_comms if _effective_status(c.due_date, c.status, local_today) == "overdue"
        )
        on_time_comms = max(0, len(u_comms) - overdue_comms)

        reporting_consistency = round((completed_visits / total_visits) * 100, 1) if total_visits else 0.0
        followup_completion = round((done_actions / len(u_actions)) * 100, 1) if u_actions else 100.0
        on_time_rate = round((on_time_comms / len(u_comms)) * 100, 1) if u_comms else 100.0

        reliability_score = (
            round(0.35 * reporting_consistency + 0.35 * followup_completion + 0.30 * on_time_rate, 1)
            if total_visits > 0
            else 0.0
        )

        employees_out.append(
            {
                "employee_id": str(u.id),
                "employee_name": u.full_name,
                "email": u.email,
                "role": u.role,
                "team_name": teams.get(u.team_id) if u.team_id else "General",
                "total_visits": total_visits,
                "completed_visits": completed_visits,
                "unique_customers_engaged": unique_customers,
                "confirmed_orders": confirmed_orders_by_name.get(u.full_name, 0),
                "reporting_consistency_pct": reporting_consistency,
                "follow_up_completion_pct": followup_completion,
                "on_time_commitment_pct": on_time_rate,
                "pending_commitments": pending_comms,
                "overdue_actions": overdue_actions + overdue_comms,
                "reliability_score": reliability_score,
            }
        )

    employees_out.sort(key=lambda r: (r["reliability_score"], r["completed_visits"]), reverse=True)
    return {
        "date_from": start_date.isoformat(),
        "date_to": end_date.isoformat(),
        "scoring_formula": (
            "Reliability Score (0–100) = 35% Reporting Consistency (confirmed ÷ logged visits) + "
            "35% Follow-up Completion (completed ÷ assigned actions) + "
            "30% On-Time Commitments (non-overdue ÷ total commitments). "
            "Raw visit volume alone never dictates the score."
        ),
        "employees": employees_out,
    }
