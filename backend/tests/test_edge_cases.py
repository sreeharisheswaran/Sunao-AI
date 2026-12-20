"""Edge-case tests: rate limiting, malformed dates, missing customer name, invalid report schema."""

from datetime import date

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.services.ai.validators import validate_and_enrich_report
from tests.conftest import auth_headers, register_org


def test_validator_handles_missing_customer_invalid_dates_and_unmatched_quotes():
    payload = {
        "schema_version": "1.0",
        "visit_information": {
            "employee_name": "Ravi",
            "customer_name": "",
            "customer_type_hint": "",
            "visit_date": "2026-12-20",
            "visit_time": "",
            "location": "",
            "visit_category": "sales_visit",
        },
        "visit_summary": {"summary": "Short note", "main_discussion_points": [], "customer_feedback": ""},
        "customer_requirements": {
            "products_or_services_requested": [],
            "issues_or_complaints": [],
            "special_requirements": [],
        },
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "delivery",
                "description": "Deliver cartons",
                "amount_or_quantity": "",
                "due_date_iso": "not-a-date",
                "due_date_raw": "",
                "confidence": "confirmed",
            }
        ],
        "business_opportunities": {
            "potential_orders": [],
            "sales_opportunities": [],
            "upselling_or_cross_selling": [],
        },
        "action_items": [],
        "follow_up": {
            "next_follow_up_date_iso": "2026-99-99",
            "next_follow_up_date_raw": "",
            "purpose": "",
            "suggested_channel": "whatsapp",
        },
        "important_warnings": {
            "pending_payments": [],
            "missed_commitments": [],
            "unresolved_complaints": [],
            "urgent_matters": [],
        },
        "detected_languages": ["English"],
        "uncertain_or_unclear_items": [],
        "missing_fields": [],
        "source_fact_grounding": ["completely fabricated quote not in transcript"],
    }
    report, warnings, _ = validate_and_enrich_report(payload, transcript_text="ok done")
    assert report.visit_information.customer_name == "Not provided"
    assert report.commitments_made[0].due_date_iso is None
    assert report.commitments_made[0].amount_or_quantity == "Not provided"
    assert report.follow_up.next_follow_up_date_iso is None
    assert any("Customer/shop name" in w for w in warnings)
    assert any("unparseable" in w for w in warnings)
    assert any("grounding quote" in w for w in warnings)


def test_health_and_ai_status_endpoints(client: TestClient):
    h = client.get("/api/v1/system/health")
    assert h.status_code == 200
    assert h.json()["database_connected"] is True

    ai = client.get("/api/v1/system/ai-status")
    assert ai.status_code == 200
    body = ai.json()
    assert body["ai_configured"] is False
    assert body["stt_configured"] is False
    assert body["llm_configured"] is False
    assert any("OPENAI_API_KEY" in item for item in body["missing_env_vars"])


def test_confirm_manual_report_without_customer_allowed_and_rate_limit_enforced(
    client: TestClient, monkeypatch
):
    org = register_org(client, email="edge@test.com")
    headers = auth_headers(org["access_token"])

    # Empty visit confirm without customer name stays "Unassigned" cleanly
    v = client.post("/api/v1/visits", headers=headers, json={}).json()
    res = client.post(
        f"/api/v1/visits/{v['id']}/confirm",
        headers=headers,
        json={
            "structured_json": {
                "visit_information": {
                    "employee_name": "Admin User",
                    "customer_name": "Not provided",
                    "visit_date": date.today().isoformat(),
                    "visit_category": "sales_visit",
                }
            }
        },
    )
    assert res.status_code == 200
    assert res.json()["customer_id"] is None

    # Test rate limit triggers 429 cleanly
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "2")
    get_settings.cache_clear()
    rate_limiter.reset()
    try:
        r1 = client.post("/api/v1/auth/login", json={"email": "edge@test.com", "password": "bad"})
        r2 = client.post("/api/v1/auth/login", json={"email": "edge@test.com", "password": "bad"})
        r3 = client.post("/api/v1/auth/login", json={"email": "edge@test.com", "password": "bad"})
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r3.status_code == 429
    finally:
        monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
        get_settings.cache_clear()
        rate_limiter.reset()
