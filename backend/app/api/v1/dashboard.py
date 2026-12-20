"""Executive and Manager dashboard analytics endpoints."""

from collections import Counter, defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.timezone import today_local
from app.api.v1.tasks import _serialize_action_item
from app.api.v1.visits import _build_visit_list_item
from app.db.models import AIReport, ActionItem, Commitment, Customer, Team, User, VisitRecord
from app.db.session import get_db
from app.schemas.dashboard import (
    CategoryBreakdown,
    DailyVisitTrend,
    EmployeeActivityRow,
    ExecutiveDashboardOut,
    ManagerDashboardOut,
    OpportunityOrComplaintRow,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboards"])


@router.get("/executive", response_model=ExecutiveDashboardOut)
def executive_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExecutiveDashboardOut:
    today = today_local()
    visit_stmt = select(VisitRecord).where(
        VisitRecord.organization_id == current_user.organization_id
    )
    if current_user.role == "field_executive":
        visit_stmt = visit_stmt.where(VisitRecord.executive_id == current_user.id)

    visits = db.scalars(
        visit_stmt.order_by(VisitRecord.visit_date.desc(), VisitRecord.created_at.desc())
    ).all()
    visit_ids = [v.id for v in visits]

    total_visits_today = sum(1 for v in visits if v.visit_date == today)
    needs_review_count = sum(1 for v in visits if v.status == "needs_review")
    reports_generated = 0
    actions: list[ActionItem] = []
    commitments: list[Commitment] = []

    if visit_ids:
        reports_generated = len(
            db.scalars(select(AIReport.id).where(AIReport.visit_id.in_(visit_ids))).all()
        )
        actions = db.scalars(
            select(ActionItem)
            .where(ActionItem.visit_id.in_(visit_ids))
            .order_by(ActionItem.due_date.asc().nulls_last())
        ).all()
        commitments = db.scalars(
            select(Commitment).where(Commitment.visit_id.in_(visit_ids))
        ).all()

    pending_follow_ups = sum(
        1 for a in actions if a.status in {"pending", "in_progress", "overdue"}
    )
    completed_follow_ups = sum(1 for a in actions if a.status == "completed")
    outstanding_commitments = sum(
        1 for c in commitments if c.status in {"pending", "overdue"}
    )
    overdue_items = sum(
        1
        for a in actions
        if a.status == "overdue" or (a.status == "pending" and a.due_date and a.due_date < today)
    ) + sum(
        1
        for c in commitments
        if c.status == "overdue" or (c.status == "pending" and c.due_date and c.due_date < today)
    )

    urgent_actions = [
        _serialize_action_item(db, a)
        for a in actions
        if a.status in {"pending", "in_progress", "overdue"}
        and (a.priority in {"urgent", "high"} or (a.due_date and a.due_date <= today))
    ][:8]

    return ExecutiveDashboardOut(
        total_visits_today=total_visits_today,
        reports_generated=reports_generated,
        pending_follow_ups=pending_follow_ups,
        completed_follow_ups=completed_follow_ups,
        outstanding_commitments=outstanding_commitments,
        overdue_items=overdue_items,
        needs_review_count=needs_review_count,
        recent_visits=[_build_visit_list_item(db, v) for v in visits[:6]],
        urgent_action_items=urgent_actions,
    )


@router.get("/manager", response_model=ManagerDashboardOut)
def manager_dashboard(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> ManagerDashboardOut:
    today = today_local()
    since_date = today - timedelta(days=days - 1)

    visits = db.scalars(
        select(VisitRecord)
        .where(
            VisitRecord.organization_id == current_user.organization_id,
            VisitRecord.visit_date >= since_date,
        )
        .order_by(VisitRecord.visit_date.desc())
    ).all()
    visit_ids = [v.id for v in visits]

    users = db.scalars(
        select(User).where(User.organization_id == current_user.organization_id)
    ).all()
    user_map = {u.id: u for u in users}
    teams = {
        t.id: t.name
        for t in db.scalars(
            select(Team).where(Team.organization_id == current_user.organization_id)
        ).all()
    }
    customers = {
        c.id: c.name
        for c in db.scalars(
            select(Customer).where(Customer.organization_id == current_user.organization_id)
        ).all()
    }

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
    reports = (
        db.scalars(select(AIReport).where(AIReport.visit_id.in_(visit_ids))).all()
        if visit_ids
        else []
    )

    confirmed_reports = sum(1 for v in visits if v.status == "confirmed")
    pending_review = sum(1 for v in visits if v.status == "needs_review")
    pending_commitments = sum(
        1 for c in commitments if c.status in {"pending", "overdue"}
    )
    overdue_follow_ups = sum(
        1
        for a in actions
        if a.status == "overdue" or (a.status == "pending" and a.due_date and a.due_date < today)
    ) + sum(
        1
        for c in commitments
        if c.status == "overdue" or (c.status == "pending" and c.due_date and c.due_date < today)
    )
    completed_action_items = sum(1 for a in actions if a.status == "completed")

    # Employee activity matrix
    emp_visits: dict = defaultdict(int)
    emp_confirmed: dict = defaultdict(int)
    emp_pending_comm: dict = defaultdict(int)
    emp_overdue: dict = defaultdict(int)
    visit_exec = {v.id: v.executive_id for v in visits}

    for v in visits:
        emp_visits[v.executive_id] += 1
        if v.status == "confirmed":
            emp_confirmed[v.executive_id] += 1
    for c in commitments:
        ex_id = visit_exec.get(c.visit_id)
        if ex_id and c.status in {"pending", "overdue"}:
            emp_pending_comm[ex_id] += 1
        if ex_id and (
            c.status == "overdue" or (c.status == "pending" and c.due_date and c.due_date < today)
        ):
            emp_overdue[ex_id] += 1
    for a in actions:
        ex_id = visit_exec.get(a.visit_id)
        if ex_id and (
            a.status == "overdue" or (a.status == "pending" and a.due_date and a.due_date < today)
        ):
            emp_overdue[ex_id] += 1

    activity_rows = [
        EmployeeActivityRow(
            employee_id=u.id,
            employee_name=u.full_name,
            email=u.email,
            team_name=teams.get(u.team_id) if u.team_id else None,
            total_visits=emp_visits[u.id],
            confirmed_reports=emp_confirmed[u.id],
            pending_commitments=emp_pending_comm[u.id],
            overdue_items=emp_overdue[u.id],
        )
        for u in users
        if u.role in {"field_executive", "manager"} or emp_visits[u.id] > 0
    ]
    activity_rows.sort(key=lambda r: r.total_visits, reverse=True)

    # Daily trend (last min(days, 14) days for clean chart readability)
    chart_days = min(days, 14)
    trend_map: dict[str, list[int]] = {}
    for i in range(chart_days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        trend_map[d] = [0, 0]
    for v in visits:
        key = v.visit_date.isoformat()
        if key in trend_map:
            trend_map[key][0] += 1
            if v.status == "confirmed":
                trend_map[key][1] += 1
    daily_trend = [
        DailyVisitTrend(date=k, total_visits=val[0], confirmed_visits=val[1])
        for k, val in trend_map.items()
    ]

    # Category breakdown
    cat_counts = Counter(v.visit_category for v in visits)
    category_breakdown = [
        CategoryBreakdown(category=k, count=v) for k, v in cat_counts.most_common()
    ]

    # Opportunities & complaints extracted from latest report per visit
    latest_report_by_visit: dict = {}
    for r in sorted(reports, key=lambda rep: rep.created_at):
        latest_report_by_visit[r.visit_id] = r
    visit_map = {v.id: v for v in visits}

    opportunities: list[OpportunityOrComplaintRow] = []
    complaints: list[OpportunityOrComplaintRow] = []
    for vid, rep in latest_report_by_visit.items():
        v = visit_map.get(vid)
        if not v:
            continue
        data = rep.confirmed_json or rep.structured_json or {}
        cname = customers.get(v.customer_id, "Unassigned") if v.customer_id else "Unassigned"
        ename = user_map[v.executive_id].full_name if v.executive_id in user_map else "Unknown"

        opp_sec = data.get("business_opportunities") or {}
        for txt in (
            (opp_sec.get("potential_orders") or [])
            + (opp_sec.get("sales_opportunities") or [])
            + (opp_sec.get("upselling_or_cross_selling") or [])
        ):
            if txt and txt != "Not provided":
                opportunities.append(
                    OpportunityOrComplaintRow(
                        visit_id=vid,
                        customer_name=cname,
                        executive_name=ename,
                        visit_date=v.visit_date.isoformat(),
                        text=txt,
                        kind="opportunity",
                    )
                )

        req_sec = data.get("customer_requirements") or {}
        warn_sec = data.get("important_warnings") or {}
        for txt in (
            (req_sec.get("issues_or_complaints") or [])
            + (warn_sec.get("unresolved_complaints") or [])
            + (warn_sec.get("pending_payments") or [])
        ):
            if txt and txt != "Not provided":
                complaints.append(
                    OpportunityOrComplaintRow(
                        visit_id=vid,
                        customer_name=cname,
                        executive_name=ename,
                        visit_date=v.visit_date.isoformat(),
                        text=txt,
                        kind="complaint",
                    )
                )

    return ManagerDashboardOut(
        total_team_visits=len(visits),
        confirmed_reports=confirmed_reports,
        pending_review=pending_review,
        pending_commitments=pending_commitments,
        overdue_follow_ups=overdue_follow_ups,
        completed_action_items=completed_action_items,
        sales_opportunities_count=len(opportunities),
        customer_complaints_count=len(complaints),
        employee_activity=activity_rows,
        daily_trend=daily_trend,
        category_breakdown=category_breakdown,
        opportunities=opportunities[:20],
        complaints=complaints[:20],
    )
