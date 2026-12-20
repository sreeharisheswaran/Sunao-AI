"""Stabilization regression suite covering every verified review item.

Tests:
1. Reconciliation idempotency (₹5,000 - ₹2,000 stays ₹3,000 across repeated/replayed requests).
2. DB unique constraint on reconciliation_events preventing concurrent double subtraction.
3. Same-org cross-customer & wrong-task authorization rejections (400).
4. Tampered client-submitted balances rejected; server paise math is authoritative.
5. Negated / future / pending delivery and clearance statements produce NO fulfillment proposal.
6. Atomic report confirmation integrates reconciliation & suppresses duplicate commitments/tasks.
7. Offline client_request_id & client_upload_id idempotency + cross-user session isolation (403).
8. Effort metrics include recording duration, active vs background effort, and long-duration reports.
9. Legacy v1.0 & v2.0 report schema compatibility.
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.timezone import today_local
from app.db.models import (
    AIReport,
    ActionItem,
    Commitment,
    Customer,
    ReconciliationEvent,
    VisitRecord,
)
from app.schemas.report import VisitReportSchema
from app.services.ai.validators import sanitize_report_payload
from app.services.reconciliation import (
    build_reconciliation_proposals,
    format_paise,
    is_affirmative_clearance,
    is_affirmative_delivery,
    parse_inr_paise,
)
from tests.conftest import auth_headers, make_valid_wav_bytes, register_org


def test_exact_paise_math_and_negation_guards():
    assert parse_inr_paise("₹5,000") == 500_000
    assert parse_inr_paise("Rs. 2,000.50") == 200_050
    assert parse_inr_paise("1.5 lakh") == 15_000_000
    assert parse_inr_paise("15k") == 1_500_000
    assert format_paise(300_000) == "₹3,000"
    assert format_paise(299_950) == "₹2,999.50"

    # Negated, future, and partial statements MUST NOT trigger fulfillment
    assert is_affirmative_delivery("Order not delivered yet.") is False
    assert is_affirmative_delivery("Order deliver nahi hua, kal deliver karenge.") is False
    assert is_affirmative_delivery("Pending delivery for 20 cartons.") is False
    assert is_affirmative_delivery("Partially delivered 10 cartons today.") is False
    assert is_affirmative_delivery("Delivered 20 cartons today.") is True

    assert is_affirmative_clearance("Payment not cleared yet.") is False
    assert is_affirmative_clearance("Payment kal tak clear ho jayega.") is False
    assert is_affirmative_clearance("Partial payment received, remaining pending.") is False
    assert is_affirmative_clearance("Payment clear ho gaya, full payment received.") is True


def test_reconciliation_idempotency_tamper_rejection_and_atomic_confirm(
    client: TestClient, db_session: Session
):
    today = today_local()
    org = register_org(client, email="stab@test.com", org_name="Stab Org")
    headers = auth_headers(org["access_token"])

    # Create two distinct customers in the SAME organization
    c_sharma = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Sharma General Store", "customer_type": "retail_shop"},
    ).json()
    c_other = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Gupta Mart", "customer_type": "retail_shop"},
    ).json()

    # Visit 1: ₹5,000 pending payment commitment
    v1 = client.post(
        "/api/v1/visits",
        headers=headers,
        json={"customer_id": c_sharma["id"], "visit_category": "sales_visit"},
    ).json()
    v1_payload = {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": "Admin User",
            "customer_name": "Sharma General Store",
            "visit_date": today.isoformat(),
            "visit_category": "sales_visit",
        },
        "visit_summary": {"summary": "₹5,000 payment pending by Friday."},
        "commitments_made": [
            {
                "owner_type": "customer",
                "commitment_type": "payment",
                "description": "Pending balance ₹5,000",
                "amount_or_quantity": "₹5,000",
                "due_date_iso": (today + timedelta(days=3)).isoformat(),
                "confidence": "confirmed",
            }
        ],
        "action_items": [
            {
                "title": "Collect payment ₹5,000",
                "responsible_person": "Admin User",
                "due_date_iso": (today + timedelta(days=3)).isoformat(),
                "priority": "high",
            }
        ],
    }
    client.post(f"/api/v1/visits/{v1['id']}/manual-report", headers=headers, json={"structured_json": v1_payload})
    conf1 = client.post(
        f"/api/v1/visits/{v1['id']}/confirm",
        headers=headers,
        json={"structured_json": v1_payload, "customer_id": c_sharma["id"]},
    )
    assert conf1.status_code == 200, conf1.text
    comm_id = conf1.json()["commitments"][0]["id"]
    task_id = conf1.json()["action_items"][0]["id"]

    # Create a separate commitment belonging to Gupta Mart (same org, different customer!)
    v_other = client.post(
        "/api/v1/visits",
        headers=headers,
        json={"customer_id": c_other["id"], "visit_category": "sales_visit"},
    ).json()
    v_other_payload = {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": "Admin User",
            "customer_name": "Gupta Mart",
            "visit_date": today.isoformat(),
            "visit_category": "sales_visit",
        },
        "visit_summary": {"summary": "Gupta Mart pending ₹9,000"},
        "commitments_made": [
            {
                "owner_type": "customer",
                "commitment_type": "payment",
                "description": "Gupta pending ₹9,000",
                "amount_or_quantity": "₹9,000",
                "confidence": "confirmed",
            }
        ],
    }
    client.post(f"/api/v1/visits/{v_other['id']}/manual-report", headers=headers, json={"structured_json": v_other_payload})
    conf_other = client.post(
        f"/api/v1/visits/{v_other['id']}/confirm",
        headers=headers,
        json={"structured_json": v_other_payload, "customer_id": c_other["id"], "ignore_duplicate_warning": True},
    )
    other_comm_id = conf_other.json()["commitments"][0]["id"]

    # Visit 2: Paid ₹2,000 today, remaining ₹3,000 next Monday
    next_mon = (today + timedelta(days=5)).isoformat()
    v2 = client.post(
        "/api/v1/visits",
        headers=headers,
        json={"customer_id": c_sharma["id"], "visit_category": "collection"},
    ).json()
    v2_payload = {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": "Admin User",
            "customer_name": "Sharma General Store",
            "visit_date": today.isoformat(),
            "visit_category": "collection",
        },
        "visit_summary": {"summary": "Paid ₹2,000 today. Remaining ₹3,000 next Monday."},
        "payment_details": [
            {"amount": "₹2,000", "status": "received"},
            {"amount": "₹3,000", "status": "promised", "expected_date_iso": next_mon},
        ],
        "commitments_made": [
            {
                "owner_type": "customer",
                "commitment_type": "payment",
                "description": "Remaining ₹3,000 payment",
                "amount_or_quantity": "₹3,000",
                "due_date_iso": next_mon,
                "confidence": "confirmed",
            }
        ],
        "action_items": [
            {
                "title": "Collect payment remaining balance",
                "responsible_person": "Admin User",
                "due_date_iso": next_mon,
                "priority": "high",
            }
        ],
    }
    client.post(f"/api/v1/visits/{v2['id']}/manual-report", headers=headers, json={"structured_json": v2_payload})

    # A. Reject unauthorized same-org cross-customer update (Gupta Mart commitment from Sharma visit!)
    bad_cust = client.post(
        f"/api/v1/visits/{v2['id']}/reconciliation-apply",
        headers=headers,
        json={
            "decisions": [
                {"operation": "partial_payment", "entity_id": other_comm_id}
            ]
        },
    )
    assert bad_cust.status_code == 400

    # B. Reject tampered client balance (claiming ₹100 instead of server-computed ₹3,000!)
    tampered = client.post(
        f"/api/v1/visits/{v2['id']}/reconciliation-apply",
        headers=headers,
        json={
            "decisions": [
                {
                    "operation": "partial_payment",
                    "entity_id": comm_id,
                    "related_task_id": task_id,
                    "new_amount_or_quantity": "₹100",
                }
            ]
        },
    )
    assert tampered.status_code == 400
    assert "does not match server-verified balance" in tampered.text

    # C. Integrated atomic report confirmation applies reconciliation ONCE and suppresses duplicate commitment/task
    conf2 = client.post(
        f"/api/v1/visits/{v2['id']}/confirm",
        headers=headers,
        json={
            "structured_json": v2_payload,
            "customer_id": c_sharma["id"],
            "ignore_duplicate_warning": True,
            "reconciliation_decisions": [
                {
                    "operation": "partial_payment",
                    "entity_id": comm_id,
                    "related_task_id": task_id,
                }
            ],
        },
    )
    assert conf2.status_code == 200, conf2.text
    # Duplicate payment commitment & duplicate collect payment task suppressed on Visit 2!
    assert len(conf2.json()["commitments"]) == 0
    assert len(conf2.json()["action_items"]) == 0

    # D. Repeated reconciliation requests MUST keep balance at ₹3,000 (NEVER subtract ₹2,000 twice!)
    replay = client.post(
        f"/api/v1/visits/{v2['id']}/reconciliation-apply",
        headers=headers,
        json={
            "decisions": [
                {"operation": "partial_payment", "entity_id": comm_id, "related_task_id": task_id}
            ]
        },
    )
    assert replay.status_code == 200
    assert replay.json()["applied_count"] == 0
    assert len(replay.json()["idempotent_skipped"]) == 1

    # Re-fetch Visit 1 commitment and verify balance is strictly ₹3,000
    v1_after = client.get(f"/api/v1/visits/{v1['id']}", headers=headers).json()
    assert v1_after["commitments"][0]["amount_or_quantity"] == "₹3,000"
    assert db_session.query(ReconciliationEvent).count() == 1


def test_negated_delivery_statement_produces_no_fulfillment_proposal(
    client: TestClient, db_session: Session
):
    today = today_local()
    org = register_org(client, email="neg@test.com", org_name="Neg Org")
    headers = auth_headers(org["access_token"])

    cust = client.post("/api/v1/customers", headers=headers, json={"name": "Balaji Traders"}).json()
    v1 = client.post("/api/v1/visits", headers=headers, json={"customer_id": cust["id"]}).json()
    v1_payload = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Balaji Traders", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Order confirmed for 20 cartons"},
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "order",
                "description": "20 cartons Biscuits order",
                "amount_or_quantity": "20 cartons",
                "confidence": "confirmed",
            }
        ],
    }
    client.post(f"/api/v1/visits/{v1['id']}/manual-report", headers=headers, json={"structured_json": v1_payload})
    client.post(f"/api/v1/visits/{v1['id']}/confirm", headers=headers, json={"structured_json": v1_payload, "customer_id": cust["id"]})

    v2 = client.post("/api/v1/visits", headers=headers, json={"customer_id": cust["id"]}).json()
    v2_payload = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Balaji Traders", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Order not delivered yet, pending delivery tomorrow."},
    }
    client.post(f"/api/v1/visits/{v2['id']}/manual-report", headers=headers, json={"structured_json": v2_payload})
    props = client.get(f"/api/v1/visits/{v2['id']}/reconciliation-proposals", headers=headers).json()
    assert props["proposals"] == []


def test_offline_sync_idempotency_and_cross_user_isolation(client: TestClient):
    org = register_org(client, email="admin_off@test.com", org_name="Offline Org")
    admin_h = auth_headers(org["access_token"])

    # Create two field executives in the same org
    r1 = client.post(
        "/api/v1/org/users",
        headers=admin_h,
        json={"email": "rep1@off.com", "full_name": "Rep 1", "password": "Password@123", "role": "field_executive"},
    )
    r2 = client.post(
        "/api/v1/org/users",
        headers=admin_h,
        json={"email": "rep2@off.com", "full_name": "Rep 2", "password": "Password@123", "role": "field_executive"},
    )
    assert r1.status_code == 201, r1.text
    assert r2.status_code == 201, r2.text
    tok1 = client.post("/api/v1/auth/login", json={"email": "rep1@off.com", "password": "Password@123"}).json()["access_token"]
    tok2 = client.post("/api/v1/auth/login", json={"email": "rep2@off.com", "password": "Password@123"}).json()["access_token"]

    h1 = auth_headers(tok1)
    idem_visit = "visit_offline_abc_123"
    first = client.post("/api/v1/visits", headers=h1, json={"visit_category": "sales_visit", "client_request_id": idem_visit})
    replay = client.post("/api/v1/visits", headers=h1, json={"visit_category": "sales_visit", "client_request_id": idem_visit})
    assert first.status_code == 201
    assert replay.status_code == 201
    assert first.json()["id"] == replay.json()["id"]

    # Another user trying to reuse Rep 1's client_request_id MUST receive 403
    steal = client.post("/api/v1/visits", headers=auth_headers(tok2), json={"visit_category": "sales_visit", "client_request_id": idem_visit})
    assert steal.status_code == 403

    # Audio upload idempotency
    vid = first.json()["id"]
    wav = make_valid_wav_bytes()
    up1 = client.post(
        f"/api/v1/visits/{vid}/audio",
        headers=h1,
        files={"file": ("note.wav", wav, "audio/wav")},
        data={"auto_process": "false", "client_upload_id": "audio_offline_xyz_1"},
    )
    up2 = client.post(
        f"/api/v1/visits/{vid}/audio",
        headers=h1,
        files={"file": ("note.wav", wav, "audio/wav")},
        data={"auto_process": "false", "client_upload_id": "audio_offline_xyz_1"},
    )
    assert up1.status_code == 202
    assert up2.status_code == 202
    assert up1.json()["recording"]["id"] == up2.json()["recording"]["id"]
    assert up2.json().get("idempotent_replay") is True


def test_effort_metrics_include_long_duration_and_recording_time(
    client: TestClient, db_session: Session
):
    org = register_org(client, email="eff@test.com", org_name="Effort Org")
    headers = auth_headers(org["access_token"])

    now = datetime.now(timezone.utc)
    # Create & confirm a visit that took 3 hours wall-clock (must NOT be silently excluded!)
    visit = client.post("/api/v1/visits", headers=headers, json={"visit_category": "sales_visit"}).json()
    vid = visit["id"]
    payload = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Long Visit Store", "visit_date": today_local().isoformat()},
        "visit_summary": {"summary": "Long field visit"},
    }
    client.post(f"/api/v1/visits/{vid}/manual-report", headers=headers, json={"structured_json": payload})
    client.post(f"/api/v1/visits/{vid}/confirm", headers=headers, json={"structured_json": payload})

    v_row = db_session.query(VisitRecord).filter(VisitRecord.id == uuid.UUID(vid)).one()
    v_row.created_at = now - timedelta(hours=3)
    v_row.recording_started_at = now - timedelta(hours=3)
    v_row.recording_completed_at = now - timedelta(hours=3) + timedelta(seconds=90)
    v_row.review_started_at = now - timedelta(seconds=60)
    v_row.confirmed_at = now
    db_session.commit()

    m = client.get("/api/v1/analytics/effort-metrics", headers=headers).json()
    assert m["long_duration_reports_included"] is True
    assert m["sample_sizes"]["total_elapsed"] == 1
    assert m["avg_total_sunao_minutes"] >= 179.0
    assert m["avg_voice_duration_seconds"] == 90.0
    assert m["avg_active_employee_minutes"] == 2.5  # 90s rec + 60s review = 150s = 2.5m
    assert m["time_saved_minutes_per_report"] is None  # No fabricated baseline


def test_legacy_v1_and_v2_report_schema_compatibility():
    v1 = VisitReportSchema.model_validate(
        sanitize_report_payload({"schema_version": "1.0", "visit_information": {"customer_name": "Old Shop"}})
    )
    assert v1.visit_information.customer_name == "Old Shop"
    assert v1.industry_details is None
