"""Tests for Sunao AI v2 upgrades: sanitizer, quality checker, clarifications, assistant, summary, performance & demo mode."""

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import today_local
from app.db.models import Customer, User
from app.schemas.report import VisitReportSchema
from app.services.ai.validators import extract_json_object, validate_and_enrich_report
from app.services.report_quality import evaluate_report_quality
from tests.conftest import auth_headers, register_org


def test_extract_json_object_handles_markdown_fences():
    raw = 'Here is your JSON:\n```json\n{"schema_version": "2.0", "visit_information": {"customer_name": "Sharma Traders"}}\n```\nDone!'
    parsed = extract_json_object(raw)
    assert parsed["visit_information"]["customer_name"] == "Sharma Traders"


def test_sanitizer_fills_missing_compatible_llm_fields():
    minimal = {
        "visit_information": {"customer_name": "Sharma Traders"},
        "visit_summary": {"summary": "Confirmed 50 cartons order; payment Friday tak."},
        "orders": [{"quantity": "50 cartons", "status": "confirmed"}],
        "payment_details": [{"status": "pending", "expected_date_raw": "Friday tak"}],
    }
    report, warnings, _ = validate_and_enrich_report(
        minimal, transcript_text="Aaj Sharma Traders gaya tha. 50 cartons ka order confirm hua."
    )
    assert report.schema_version == "2.0"
    assert report.visit_information.customer_name == "Sharma Traders"
    assert report.orders[0].quantity == "50 cartons"
    assert report.payment_details[0].amount == "Not provided"
    assert isinstance(warnings, list)


def test_report_quality_checker_distinguishes_ready_vs_incomplete():
    complete = VisitReportSchema.model_validate(
        {
            "visit_information": {
                "employee_name": "Ravi",
                "customer_name": "Sharma Traders",
                "visit_date": today_local().isoformat(),
                "visit_category": "sales_visit",
            },
            "visit_summary": {
                "summary": "Confirmed 50 cartons order with delivery Friday and payment due Friday.",
            },
            "orders": [
                {
                    "product": "Standard SKU",
                    "quantity": "50 cartons",
                    "status": "confirmed",
                    "delivery_deadline_iso": today_local().isoformat(),
                    "delivery_deadline_raw": "Friday",
                }
            ],
            "payment_details": [
                {
                    "amount": "Rs. 45,000",
                    "status": "promised",
                    "expected_date_iso": today_local().isoformat(),
                    "expected_date_raw": "Friday",
                }
            ],
            "follow_up": {
                "next_follow_up_date_iso": today_local().isoformat(),
                "next_follow_up_date_raw": "next week",
                "purpose": "Verify payment and dispatch",
                "suggested_channel": "whatsapp",
            },
        }
    )
    q_ready = evaluate_report_quality(complete, has_linked_customer=True)
    assert q_ready["status"] == "ready"
    assert q_ready["score"] >= 90
    assert q_ready["unanswered_count"] == 0

    incomplete = VisitReportSchema.model_validate(
        {
            "visit_information": {"customer_name": "Not provided"},
            "visit_summary": {"summary": "Short"},
            "orders": [{"product": "Cartons", "quantity": "Not provided", "status": "confirmed"}],
            "payment_details": [{"amount": "Not provided", "status": "pending", "expected_date_raw": "soon"}],
        }
    )
    q_bad = evaluate_report_quality(incomplete, has_linked_customer=False)
    assert q_bad["status"] == "incomplete"
    assert q_bad["score"] < 55
    questions = " ".join(q["question"] for q in q_bad["clarification_questions"])
    assert "expected payment date" in questions.lower()
    assert "exact quantity" in questions.lower()


def test_clarifications_endpoint_and_reconfirm_preserves_in_progress_and_deduplicates(client: TestClient):
    org = register_org(client, email="v2@test.com")
    headers = auth_headers(org["access_token"])

    visit = client.post("/api/v1/visits", headers=headers, json={"visit_category": "sales_visit"}).json()
    vid = visit["id"]

    # Create manual draft with vague payment date & missing qty
    draft_payload = {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": "Admin User",
            "customer_name": "Sharma Traders",
            "visit_date": today_local().isoformat(),
            "visit_category": "sales_visit",
        },
        "visit_summary": {"summary": "Visited Sharma Traders for order booking and payment check."},
        "orders": [{"product": "Snacks Mix", "quantity": "Not provided", "status": "confirmed"}],
        "payment_details": [{"amount": "Not provided", "status": "pending", "expected_date_raw": "soon"}],
        "action_items": [
            {"title": "Dispatch order", "responsible_person": "Admin User", "priority": "high"},
            {"title": "Dispatch   order", "responsible_person": "Admin User", "priority": "high"},
        ],
    }
    res = client.post(f"/api/v1/visits/{vid}/manual-report", headers=headers, json={"structured_json": draft_payload})
    assert res.status_code == 200

    # Answer clarification questions
    clar = client.post(
        f"/api/v1/visits/{vid}/clarifications",
        headers=headers,
        json={
            "answers": {
                "order_qty_0": "50 cartons",
                "payment_date_0": today_local().isoformat(),
                "payment_amt_0": "Rs. 45,000",
            }
        },
    )
    assert clar.status_code == 200, clar.text
    rep = clar.json()["latest_report"]
    assert rep["structured_json"]["orders"][0]["quantity"] == "50 cartons"
    assert rep["structured_json"]["payment_details"][0]["amount"] == "Rs. 45,000"
    assert rep["quality_check_json"]["score"] > 70

    # Confirm deduplicates "Dispatch order" into 1 task & creates customer with last_visited_at
    conf = client.post(
        f"/api/v1/visits/{vid}/confirm",
        headers=headers,
        json={
            "structured_json": rep["structured_json"],
            "create_new_customer": True,
            "new_customer_name": "Sharma Traders",
            "ignore_duplicate_warning": True,
        },
    )
    assert conf.status_code == 200, conf.text
    assert len(conf.json()["action_items"]) == 1
    act_id = conf.json()["action_items"][0]["id"]

    # Move task to in_progress, then re-confirm -> status MUST be preserved!
    client.patch(f"/api/v1/action-items/{act_id}", headers=headers, json={"status": "in_progress"})
    reconf = client.post(
        f"/api/v1/visits/{vid}/confirm",
        headers=headers,
        json={
            "structured_json": rep["structured_json"],
            "customer_id": conf.json()["customer_id"],
            "ignore_duplicate_warning": True,
        },
    )
    assert reconf.status_code == 200
    assert reconf.json()["action_items"][0]["status"] == "in_progress"


def test_hackathon_demo_mode_assistant_summary_and_employee_analytics(
    client: TestClient, db_session: Session
):
    # Real org must NEVER be resettable by demo reset!
    real_org = register_org(client, org_name="Real Prod Co", email="real@prod.com")
    assert (
        client.post("/api/v1/demo/reset", headers=auth_headers(real_org["access_token"])).status_code
        == 403
    )

    # Enter isolated Hackathon Demo as Manager
    demo_mgr = client.post("/api/v1/demo/enter", json={"role": "manager"})
    assert demo_mgr.status_code == 200, demo_mgr.text
    mgr_data = demo_mgr.json()
    assert mgr_data["is_demo"] is True
    mgr_h = auth_headers(mgr_data["access_token"])

    # Verify 5 demo users and 22 demo customers exist in the isolated org
    demo_org_id = mgr_data["user"]["organization_id"]
    import uuid
    oid = uuid.UUID(demo_org_id)
    assert len(db_session.scalars(select(User).where(User.organization_id == oid)).all()) == 5
    assert len(db_session.scalars(select(Customer).where(Customer.organization_id == oid)).all()) == 22

    # Demo Field Executive blocked from Manager Assistant & analytics
    demo_exec = client.post("/api/v1/demo/enter", json={"role": "field_executive"}).json()
    exec_h = auth_headers(demo_exec["access_token"])
    assert (
        client.post(
            "/api/v1/assistant/ask",
            headers=exec_h,
            json={"question": "Which payments are overdue?"},
        ).status_code
        == 403
    )

    # Conversational Manager Assistant returns live grounded DB records + session history
    q1 = client.post(
        "/api/v1/assistant/ask",
        headers=mgr_h,
        json={"question": "Which payments are overdue?"},
    )
    assert q1.status_code == 200, q1.text
    q1_body = q1.json()
    assert q1_body["message"]["intent"] == "overdue_payments"
    assert q1_body["message"]["data_payload"]["headline_metrics"][0]["value"] >= 2
    sid = q1_body["session_id"]

    # Follow-up question stays in same session
    q2 = client.post(
        "/api/v1/assistant/ask",
        headers=mgr_h,
        json={"question": "Which customers haven't been visited recently?", "session_id": sid},
    )
    assert q2.status_code == 200
    assert q2.json()["message"]["intent"] == "unvisited_customers"
    assert len(q2.json()["message"]["data_payload"]["records"]) >= 5

    # Daily summary
    today_iso = date.today().isoformat()
    ds = client.get(
        f"/api/v1/analytics/daily-summary?date_from={today_iso}&date_to={today_iso}&use_ai_insights=false",
        headers=mgr_h,
    )
    assert ds.status_code == 200, ds.text
    ds_body = ds.json()
    assert ds_body["metrics"]["overdue_payments_count"] >= 2
    assert len(ds_body["sunao_insights"]["observations"]) >= 1

    # Employee performance analytics
    perf = client.get("/api/v1/analytics/employees", headers=mgr_h)
    assert perf.status_code == 200, perf.text
    perf_body = perf.json()
    assert "35% Reporting Consistency" in perf_body["scoring_formula"]
    assert len(perf_body["employees"]) >= 3

    # Demo reset succeeds cleanly for demo org & keeps real org intact
    rst = client.post("/api/v1/demo/reset", headers=mgr_h)
    assert rst.status_code == 200
    assert (
        client.get("/api/v1/auth/me", headers=auth_headers(real_org["access_token"])).status_code
        == 200
    )
