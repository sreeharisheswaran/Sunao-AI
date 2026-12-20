"""Targeted regression tests for final Sunao AI hardening items."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.timezone import today_local
from tests.conftest import auth_headers, register_org


def test_stale_proposal_rejected_with_409_preventing_overwrite(client: TestClient):
    """Two separate visits competing on the same ₹5,000 commitment must NOT overwrite each other."""
    today = today_local()
    org = register_org(client, email="occ@test.com", org_name="OCC Org")
    h = auth_headers(org["access_token"])

    cust = client.post("/api/v1/customers", headers=h, json={"name": "Verma Store"}).json()
    v1 = client.post("/api/v1/visits", headers=h, json={"customer_id": cust["id"]}).json()
    p1 = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Verma Store", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "₹5,000 pending payment"},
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
    }
    client.post(f"/api/v1/visits/{v1['id']}/manual-report", headers=h, json={"structured_json": p1})
    conf1 = client.post(
        f"/api/v1/visits/{v1['id']}/confirm",
        headers=h,
        json={"structured_json": p1, "customer_id": cust["id"]},
    )
    comm_id = conf1.json()["commitments"][0]["id"]

    # Visit A & Visit B both fetch proposals while balance is ₹5,000 (500000 paise)
    va = client.post("/api/v1/visits", headers=h, json={"customer_id": cust["id"]}).json()
    vb = client.post("/api/v1/visits", headers=h, json={"customer_id": cust["id"]}).json()
    pa = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Verma Store", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Paid ₹2,000 today."},
        "payment_details": [{"amount": "₹2,000", "status": "received"}],
    }
    pb = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Verma Store", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Paid ₹1,000 today."},
        "payment_details": [{"amount": "₹1,000", "status": "received"}],
    }
    client.post(f"/api/v1/visits/{va['id']}/manual-report", headers=h, json={"structured_json": pa})
    client.post(f"/api/v1/visits/{vb['id']}/manual-report", headers=h, json={"structured_json": pb})

    prop_a = client.get(f"/api/v1/visits/{va['id']}/reconciliation-proposals", headers=h).json()["proposals"][0]
    prop_b = client.get(f"/api/v1/visits/{vb['id']}/reconciliation-proposals", headers=h).json()["proposals"][0]
    assert prop_a["before"]["amount_paise"] == 500_000
    assert prop_b["before"]["amount_paise"] == 500_000

    # Visit A commits first -> ₹5,000 becomes ₹3,000
    res_a = client.post(
        f"/api/v1/visits/{va['id']}/confirm",
        headers=h,
        json={
            "structured_json": pa,
            "customer_id": cust["id"],
            "ignore_duplicate_warning": True,
            "reconciliation_decisions": [
                {
                    "operation": "partial_payment",
                    "entity_id": comm_id,
                    "expected_status": prop_a["before"]["status"],
                    "expected_amount_paise": prop_a["before"]["amount_paise"],
                }
            ],
        },
    )
    assert res_a.status_code == 200, res_a.text

    # Visit B attempts confirm with stale expected_amount_paise=500000 -> MUST reject 409!
    res_b = client.post(
        f"/api/v1/visits/{vb['id']}/confirm",
        headers=h,
        json={
            "structured_json": pb,
            "customer_id": cust["id"],
            "ignore_duplicate_warning": True,
            "reconciliation_decisions": [
                {
                    "operation": "partial_payment",
                    "entity_id": comm_id,
                    "expected_status": prop_b["before"]["status"],
                    "expected_amount_paise": prop_b["before"]["amount_paise"],
                }
            ],
        },
    )
    assert res_b.status_code == 409
    assert "stale proposal" in res_b.text.lower()

    # Visit A's ₹3,000 balance MUST remain intact and Visit B MUST stay unconfirmed!
    v1_check = client.get(f"/api/v1/visits/{v1['id']}", headers=h).json()
    assert v1_check["commitments"][0]["amount_or_quantity"] == "₹3,000"
    vb_check = client.get(f"/api/v1/visits/{vb['id']}", headers=h).json()
    assert vb_check["status"] != "confirmed"


def test_precise_duplicate_prevention_preserves_unrelated_new_obligations(client: TestClient):
    """Reconciling a prior ₹5,000 payment must NOT suppress a brand-new ₹12,000 order/payment."""
    today = today_local()
    org = register_org(client, email="prec@test.com", org_name="Prec Org")
    h = auth_headers(org["access_token"])

    cust = client.post("/api/v1/customers", headers=h, json={"name": "Mehta Retail"}).json()
    v1 = client.post("/api/v1/visits", headers=h, json={"customer_id": cust["id"]}).json()
    p1 = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Mehta Retail", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Old balance ₹5,000 pending"},
        "commitments_made": [
            {
                "owner_type": "customer",
                "commitment_type": "payment",
                "description": "Old balance ₹5,000",
                "amount_or_quantity": "₹5,000",
                "confidence": "confirmed",
            }
        ],
    }
    client.post(f"/api/v1/visits/{v1['id']}/manual-report", headers=h, json={"structured_json": p1})
    conf1 = client.post(
        f"/api/v1/visits/{v1['id']}/confirm",
        headers=h,
        json={"structured_json": p1, "customer_id": cust["id"]},
    )
    old_comm_id = conf1.json()["commitments"][0]["id"]

    # Visit 2 reconciles ₹5,000 (₹2,000 paid -> ₹3,000 left) AND books a NEW ₹12,000 order + task!
    v2 = client.post("/api/v1/visits", headers=h, json={"customer_id": cust["id"]}).json()
    p2 = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Mehta Retail", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Paid ₹2,000 of old ₹5,000 balance. New order 15 cartons tea ₹12,000."},
        "payment_details": [{"amount": "₹2,000", "status": "received"}],
        "commitments_made": [
            {
                "owner_type": "customer",
                "commitment_type": "payment",
                "description": "Remaining ₹3,000 balance",
                "amount_or_quantity": "₹3,000",
                "confidence": "confirmed",
            },
            {
                "owner_type": "customer",
                "commitment_type": "payment",
                "description": "New tea order advance ₹12,000",
                "amount_or_quantity": "₹12,000",
                "confidence": "confirmed",
            },
            {
                "owner_type": "employee",
                "commitment_type": "order",
                "description": "Supply 15 cartons tea",
                "amount_or_quantity": "15 cartons",
                "confidence": "confirmed",
            },
        ],
        "action_items": [
            {
                "title": "Collect payment ₹3,000 balance",
                "responsible_person": "Admin User",
                "priority": "high",
            },
            {
                "title": "Dispatch 15 cartons tea",
                "responsible_person": "Admin User",
                "priority": "high",
            },
        ],
    }
    client.post(f"/api/v1/visits/{v2['id']}/manual-report", headers=h, json={"structured_json": p2})
    conf2 = client.post(
        f"/api/v1/visits/{v2['id']}/confirm",
        headers=h,
        json={
            "structured_json": p2,
            "customer_id": cust["id"],
            "ignore_duplicate_warning": True,
            "reconciliation_decisions": [
                {
                    "operation": "partial_payment",
                    "entity_id": old_comm_id,
                    "expected_status": "pending",
                    "expected_amount_paise": 500_000,
                }
            ],
        },
    )
    assert conf2.status_code == 200, conf2.text
    comms = conf2.json()["commitments"]
    tasks = conf2.json()["action_items"]
    # Duplicate ₹3,000 balance suppressed, while brand-new ₹12,000 payment AND 15 cartons order ARE preserved!
    assert all(c["amount_or_quantity"] != "₹3,000" for c in comms)
    assert any(c["amount_or_quantity"] == "₹12,000" for c in comms)
    assert any(c["amount_or_quantity"] == "15 cartons" for c in comms)
    assert any("Dispatch 15 cartons tea" in t["title"] for t in tasks)
    assert all("₹3,000" not in t["title"] for t in tasks)


def test_effort_metrics_accuracy_labels_exact_vs_approximate(client: TestClient):
    today = today_local()
    org = register_org(client, email="acc@test.com", org_name="Acc Org")
    h = auth_headers(org["access_token"])

    now = datetime.now(timezone.utc)
    v = client.post(
        "/api/v1/visits",
        headers=h,
        json={
            "visit_category": "sales_visit",
            "recording_started_at": (now - timedelta(seconds=120)).isoformat(),
            "recording_completed_at": (now - timedelta(seconds=60)).isoformat(),
        },
    ).json()
    p = {
        "schema_version": "2.0",
        "visit_information": {"customer_name": "Acc Store", "visit_date": today.isoformat()},
        "visit_summary": {"summary": "Quick test visit"},
    }
    client.post(f"/api/v1/visits/{v['id']}/manual-report", headers=h, json={"structured_json": p})
    client.post(
        f"/api/v1/visits/{v['id']}/confirm",
        headers=h,
        json={
            "structured_json": p,
            "review_started_at": (now - timedelta(seconds=30)).isoformat(),
        },
    )

    m = client.get("/api/v1/analytics/effort-metrics", headers=h).json()
    assert m["metric_accuracy"]["voice_duration"] == "exact"
    assert m["metric_accuracy"]["employee_review"] == "exact"
    assert m["avg_voice_duration_seconds"] == 60.0
