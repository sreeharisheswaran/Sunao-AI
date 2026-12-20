"""Aggregate v1 API router."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    customers,
    dashboard,
    demo,
    extensions,
    followups,
    intelligence,
    notifications,
    org,
    system,
    tasks,
    visits,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(demo.router)
api_router.include_router(org.router)
api_router.include_router(customers.router)
api_router.include_router(visits.router)
api_router.include_router(tasks.action_items_router)
api_router.include_router(tasks.commitments_router)
api_router.include_router(followups.router)
api_router.include_router(dashboard.router)
api_router.include_router(intelligence.router)
api_router.include_router(extensions.router)
api_router.include_router(notifications.notifications_router)
api_router.include_router(notifications.audit_router)
