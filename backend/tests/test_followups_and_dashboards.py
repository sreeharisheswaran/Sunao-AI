"""Tests for report confirmation, duplicate detection, follow-up authorization, and dashboards."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, create_org_user, register_org


def _sample_confirm_payload(customer_name: str = "Sharma General Store", past_due: bool = False):
    due = (date.today() - timedelta(days=2) if past_due else date.today() + timedelta(days=2)).isoformat()
    return {
        "schema_version": "1.0",
        "visit_information": {
            "employee_name": "Ravi Verma",
            "customer_name": customer_name,
            "customer_type_hint": "retail_shop",
            "visit_date": date.today().isoformat(),
            "visit_time": "10:30",
            "location": "Sector 18, Noida",
            "visit_category": "sales_visit",
        },
        "visit_summary": {
            "summary": "Confirmed 20 cartons order; pending payment discussed.",
            "main_discussion_points": ["Pending payment", "20 cartons order"],
            "customer_feedback": "Good product demand",
        },
        "customer_requirements": {
            "products_or_services_requested": ["20 cartons"],
            "issues_or_complaints": ["Damaged outer box in prior shipment"],
            "special_requirements": [],
        },
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "payment",
                "description": "Verify pending payment clearance",
                "amount_or_quantity": "Not provided",
                "due_date_iso": due,
                "due_date_raw": "kal tak",
                "confidence": "confirmed",
            }
        ],
        "business_opportunities": {
            "potential_orders": ["20 cartons repeat monthly order"],
            "sales_opportunities": ["Pitch festive packs"],
            "upselling_or_cross_selling": [],
        },
        "action_items": [
            {
                "title": "Schedule 20 cartons delivery",
                "description": "Book dispatch van",
                "responsible_person": "Ravi Verma",
                "responsible_role": "employee",
                "due_date_iso": due,
                "due_date_raw": "Friday",
                "priority": "urgent",
                "confidence": "confirmed",
            }
        ],
        "follow_up": {
            "next_follow_up_date_iso": due,
            "next_follow_up_date_raw": "tomorrow",
            "purpose": "Confirm delivery slot",
            "suggested_channel": "whatsapp",
        },
        "important_warnings": {
            "pending_payments": ["Previous order payment pending"],
            "missed_commitments": [],
            "unresolved_complaints": ["Damaged outer box"],
            "urgent_matters": ["Escalate warehouse check"],
        },
        "detected_languages": ["Hinglish"],
        "uncertain_or_unclear_items": [],
        "missing_fields": ["payment_amount"],
        "source_fact_grounding": [],
    }


def test_confirm_creates_customer_syncs_tasks_blocks_duplicate_and_updates_dashboards(
    client: TestClient,
):
    org = register_org(client, email="boss@acme.com")
    mgr = create_org_user(
        client, org["access_token"], full_name="Priya Manager", email="mgr@acme.com", role="manager"
    )
    exec_u = create_org_user(
        client,
        org["access_token"],
        full_name="Ravi Verma",
        email="ravi@acme.com",
        role="field_executive",
    )
    exec_h = auth_headers(exec_u["access_token"])
    mgr_h = auth_headers(mgr["access_token"])

    # 1. Create visit + manual transcript (without AI key)
    v1 = client.post("/api/v1/visits", headers=exec_h, json={"visit_category": "sales_visit"}).json()
    t_res = client.post(
        f"/api/v1/visits/{v1['id']}/transcript",
        headers=exec_h,
        json={"raw_text": "Aaj Sharma General Store visit kiya, 20 cartons order confirm.", "run_ai_extraction": False},
    )
    assert t_res.status_code == 200
    t_id = t_res.json()["transcriptions"][0]["id"]

    # Edit transcript preserves original raw_text
    edit_t = client.patch(
        f"/api/v1/visits/{v1['id']}/transcript/{t_id}",
        headers=exec_h,
        json={"edited_text": "Aaj Sharma General Store visit kiya, 20 cartons order confirmed."},
    )
    assert edit_t.status_code == 200
    assert edit_t.json()["is_user_edited"] is True
    assert edit_t.json()["raw_text"] == "Aaj Sharma General Store visit kiya, 20 cartons order confirm."

    # 2. Confirm visit creating new customer + overdue commitment/action to test manager alerts
    confirm = client.post(
        f"/api/v1/visits/{v1['id']}/confirm",
        headers=exec_h,
        json={
            "structured_json": _sample_confirm_payload(past_due=True),
            "create_new_customer": True,
            "new_customer_name": "Sharma General Store",
            "new_customer_type": "retail_shop",
            "new_customer_city": "Noida",
        },
    )
    assert confirm.status_code == 200, confirm.text
    detail = confirm.json()
    assert detail["status"] == "confirmed"
    assert detail["customer_name"] == "Sharma General Store"
    assert len(detail["action_items"]) == 1
    assert detail["action_items"][0]["status"] == "overdue"
    assert len(detail["commitments"]) == 1
    cust_id = detail["customer_id"]

    # 3. Attempting duplicate confirmation same customer+date+transcript triggers 409 warning!
    v2 = client.post("/api/v1/visits", headers=exec_h, json={"customer_id": cust_id}).json()
    client.post(
        f"/api/v1/visits/{v2['id']}/transcript",
        headers=exec_h,
        json={
            "raw_text": "Aaj Sharma General Store visit kiya, 20 cartons order confirmed.",
            "run_ai_extraction": False,
        },
    )
    dup_confirm = client.post(
        f"/api/v1/visits/{v2['id']}/confirm",
        headers=exec_h,
        json={
            "structured_json": _sample_confirm_payload(past_due=False),
            "customer_id": cust_id,
            "ignore_duplicate_warning": False,
        },
    )
    assert dup_confirm.status_code == 409

    # 4. Follow-up draft requires explicit authorization before approval (never auto-sends)
    fu = client.post(
        f"/api/v1/visits/{v1['id']}/follow-ups/manual",
        headers=exec_h,
        json={"body": "Hello Sharma Ji, noted 20 cartons order."},
    )
    assert fu.status_code == 201
    fu_id = fu.json()["id"]

    assert (
        client.post(
            f"/api/v1/follow-ups/{fu_id}/authorize",
            headers=exec_h,
            json={"explicit_authorization": False},
        ).status_code
        == 400
    )
    auth_ok = client.post(
        f"/api/v1/follow-ups/{fu_id}/authorize",
        headers=exec_h,
        json={"explicit_authorization": True},
    )
    assert auth_ok.status_code == 200
    assert auth_ok.json()["status"] == "authorized"

    # 5. Executive & Manager dashboards reflect real database state + manager received complaint alert
    exec_dash = client.get("/api/v1/dashboard/executive", headers=exec_h).json()
    assert exec_dash["total_visits_today"] == 2
    assert exec_dash["overdue_items"] == 2  # 1 overdue action + 1 overdue commitment

    mgr_dash = client.get("/api/v1/dashboard/manager?days=30", headers=mgr_h).json()
    assert mgr_dash["confirmed_reports"] == 1
    assert mgr_dash["sales_opportunities_count"] >= 1
    assert mgr_dash["customer_complaints_count"] >= 1

    notifs = client.get("/api/v1/notifications", headers=mgr_h).json()
    assert any(n["type"] == "complaint_alert" for n in notifs)

    # Complete action item and confirm dashboard count updates
    act_id = detail["action_items"][0]["id"]
    done = client.patch(
        f"/api/v1/action-items/{act_id}", headers=exec_h, json={"status": "completed"}
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"

    # Audit log captures transcript edit + confirmation + follow-up approval
    audit = client.get("/api/v1/audit-logs", headers=mgr_h).json()
    actions = {a["action"] for a in audit}
    assert "transcript_edited" in actions
    assert "visit_report_confirmed" in actions
    assert "followup_authorized" in actions
