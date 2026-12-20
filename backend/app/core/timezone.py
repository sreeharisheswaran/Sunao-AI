"""Timezone-aware date/time helpers (defaults to Asia/Kolkata / IST)."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import get_settings


def get_app_tz():
    tz_name = (get_settings().APP_TIMEZONE or "Asia/Kolkata").strip()
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


def today_local() -> date:
    return datetime.now(get_app_tz()).date()


def now_local() -> datetime:
    return datetime.now(get_app_tz())
