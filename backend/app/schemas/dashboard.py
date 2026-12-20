"""Executive & Manager dashboard analytics, notifications, and audit log schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import ORMModel
from app.schemas.visit import ActionItemOut, VisitListItem


class ExecutiveDashboardOut(BaseModel):
    total_visits_today: int
    reports_generated: int
    pending_follow_ups: int
    completed_follow_ups: int
    outstanding_commitments: int
    overdue_items: int
    needs_review_count: int
    recent_visits: list[VisitListItem]
    urgent_action_items: list[ActionItemOut]


class EmployeeActivityRow(BaseModel):
    employee_id: uuid.UUID
    employee_name: str
    email: str
    team_name: str | None = None
    total_visits: int
    confirmed_reports: int
    pending_commitments: int
    overdue_items: int


class DailyVisitTrend(BaseModel):
    date: str
    total_visits: int
    confirmed_visits: int


class CategoryBreakdown(BaseModel):
    category: str
    count: int


class OpportunityOrComplaintRow(BaseModel):
    visit_id: uuid.UUID
    customer_name: str
    executive_name: str
    visit_date: str
    text: str
    kind: str  # opportunity | complaint | warning


class ManagerDashboardOut(BaseModel):
    total_team_visits: int
    confirmed_reports: int
    pending_review: int
    pending_commitments: int
    overdue_follow_ups: int
    completed_action_items: int
    sales_opportunities_count: int
    customer_complaints_count: int
    employee_activity: list[EmployeeActivityRow]
    daily_trend: list[DailyVisitTrend]
    category_breakdown: list[CategoryBreakdown]
    opportunities: list[OpportunityOrComplaintRow]
    complaints: list[OpportunityOrComplaintRow]


class NotificationOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID | None = None
    type: str
    title: str
    message: str
    severity: str
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class AuditLogOut(ORMModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    entity_type: str
    entity_id: str
    action: str
    summary: str
    before_json: dict[str, Any] | None = None
    after_json: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime
