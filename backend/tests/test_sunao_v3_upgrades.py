"""Tests for Sunao AI v3 upgrades: STT critical terms, industry templates, reconciliation, effort metrics & exports."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timezone import today_local
from app.db.models import AIReport, ActionItem, AuditLog, Commitment, Customer, Organization, User, VisitRecord
from app.schemas.report import VisitReportSchema
from app.services.ai.deepgram_client import DeepgramClient, detect_critical_terms
from app.services.ai.validators import sanitize_report_payload
from app.services.reconciliation import (
    apply_reconciliation_decisions,
    build_reconciliation_proposals,
    parse_inr_amount,
)
from tests.conftest import auth_headers, make_valid_wav_bytes, register_org


def test_deepgram_numerals_and_critical_word_uncertainty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test-v3")
    monkeypatch.setenv("DEEPGRAM_MODEL", "nova-3")
    get_settings.cache_clear()

    audio_file = tmp_path / "num.wav"
    audio_file.write_bytes(make_valid_wav_bytes())

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(
            200,
            json={
                "results": {
                    "channels": [
                        {
                            "alternatives": [
                                {
                                    "transcript": "Sharma Traders ne ₹15,000 kal tak promised kiya, 15 cartons cancel nahi.",
                                    "confidence": 0.88,
                                    "languages": ["hi", "en"],
                                    "words": [
                                        {"word": "15000", "punctuated_word": "₹15,000", "confidence": 0.61, "start": 1.0, "end": 1.5},
                                        {"word": "traders", "punctuated_word": "Traders", "confidence": 0.60, "start": 0.2, "end": 0.6},
                                    ],
                                }
                            ]
                        }
                    ],
                    "utterances": [
                        {
                            "start": 0.0,
                            "end": 3.0,
                            "transcript": "Sharma Traders ne ₹15,000 kal tak promised kiya, 15 cartons cancel nahi.",
                            "confidence": 0.88,
                        }
                    ],
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        out = DeepgramClient(http_client=http).transcribe_file(audio_path=audio_file)

    assert "numerals=true" in captured["url"]
    assert any("₹15,000" in u["text"] for u in out["uncertain_segments"])
    # Non-critical word with low confidence is not added redundantly here
    assert all(u["text"] != "Traders" for u in out["uncertain_segments"])
    terms = detect_critical_terms("Kal diya tha 15 cartons ₹1,500 nahi")
    assert any(t.lower() == "kal" for t in terms)
    assert any("15" in t for t in terms)


def test_parse_inr_amount_and_industry_schema_backcompat():
    assert parse_inr_amount("₹1,500") == 1500.0
    assert parse_inr_amount("Rs. 15,000") == 15000.0
    assert parse_inr_amount("1.5 lakh") == 150000.0
    assert parse_inr_amount("15k") == 15000.0
    assert parse_inr_amount("Not provided") is None

    # Legacy v1.0 style payload remains valid
    legacy = VisitReportSchema.model_validate(
        sanitize_report_payload(
            {
                "schema_version": "1.0",
                "visit_information": {"customer_name": "Sharma Store"},
                "visit_summary": {"summary": "Routine check"},
            }
        )
    )
    assert legacy.industry_details is None
    assert legacy.evidence_quotes == []

    # Pharma & Insurance optional templates validate cleanly
    pharma = VisitReportSchema.model_validate(
        sanitize_report_payload(
            {
                "visit_information": {"customer_name": "Apollo Pharmacy", "visit_category": "doctor_call"},
                "industry_details": {
                    "pharma": {
                        "facility_or_doctor": "Apollo Care Pharmacy",
                        "products_discussed": ["CardioPlus 10mg"],
                        "samples_discussed_or_provided": ["5 sample packs"],
                        "stock_requirements": ["30 strips"],
                    }
                },
                "evidence_quotes": [
                    {"field": "stock_requirements", "quote": "30 strips chahiye", "support_type": "explicit"}
                ],
            }
        )
    )
    assert pharma.industry_details is not None
    assert pharma.industry_details.pharma is not None
    assert pharma.industry_details.pharma.stock_requirements == ["30 strips"]
    assert pharma.evidence_quotes[0].support_type == "explicit"

    ins = VisitReportSchema.model_validate(
        sanitize_report_payload(
            {
                "visit_information": {"customer_name": "SafeGuard Yard", "visit_category": "inspection"},
                "industry_details": {
                    "insurance": {
                        "site_or_property": "Warehouse Block B",
                        "claim_or_policy_ref": "CLM-2026-991",
                        "documents_pending": ["Fire NOC"],
                        "observation_basis": "independently_verified",
                    }
                },
            }
        )
    )
    assert ins.industry_details.insurance.observation_basis == "independently_verified"


def test_cross_visit_payment_reconciliation_partial_full_ambiguous_and_tenant_isolation(
    db_session: Session,
):
    today = today_local()
    org_a = Organization(name="Org A", slug="org-a-rec", industry="fmcg")
    org_b = Organization(name="Org B", slug="org-b-rec", industry="fmcg")
    db_session.add_all([org_a, org_b])
    db_session.flush()

    user_a = User(
        organization_id=org_a.id,
        email="rep_a@rec.test",
        full_name="Ravi",
        password_hash="x",
        role="field_executive",
    )
    user_b = User(
        organization_id=org_b.id,
        email="rep_b@rec.test",
        full_name="Other",
        password_hash="x",
        role="field_executive",
    )
    db_session.add_all([user_a, user_b])
    db_session.flush()

    cust = Customer(
        organization_id=org_a.id,
        assigned_executive_id=user_a.id,
        name="Sharma General Store",
        normalized_name="sharma general store",
        customer_type="retail_shop",
    )
    db_session.add(cust)
    db_session.flush()

    # Visit 1: ₹5,000 pending
    v1 = VisitRecord(
        organization_id=org_a.id,
        executive_id=user_a.id,
        customer_id=cust.id,
        visit_date=today - timedelta(days=5),
        visit_category="sales_visit",
        status="confirmed",
    )
    db_session.add(v1)
    db_session.flush()
    comm = Commitment(
        organization_id=org_a.id,
        visit_id=v1.id,
        customer_id=cust.id,
        owner_type="customer",
        commitment_type="payment",
        description="Pending payment for last order",
        amount_or_quantity="₹5,000",
        due_date=today - timedelta(days=1),
        status="overdue",
    )
    task = ActionItem(
        organization_id=org_a.id,
        visit_id=v1.id,
        customer_id=cust.id,
        title="Collect pending payment",
        description="Follow up on ₹5,000",
        responsible_person="Ravi",
        due_date=today - timedelta(days=1),
        priority="high",
        status="overdue",
    )
    db_session.add_all([comm, task])
    db_session.commit()

    # Visit 2: Paid ₹2,000 today, remaining ₹3,000 next Monday
    next_mon = (today + timedelta(days=3)).isoformat()
    v2 = VisitRecord(
        organization_id=org_a.id,
        executive_id=user_a.id,
        customer_id=cust.id,
        visit_date=today,
        visit_category="collection",
        status="needs_review",
    )
    db_session.add(v2)
    db_session.flush()
    db_session.add(
        AIReport(
            organization_id=org_a.id,
            visit_id=v2.id,
            schema_version="2.0",
            source_mode="manual_entry",
            model_name="manual-entry",
            structured_json={
                "visit_summary": {"summary": "Paid ₹2,000 today, remaining ₹3,000 next Monday."},
                "payment_details": [
                    {"amount": "₹2,000", "status": "received"},
                    {"amount": "₹3,000", "status": "promised", "expected_date_iso": next_mon},
                ],
            },
        )
    )
    db_session.commit()

    prop2 = build_reconciliation_proposals(db_session, visit=v2)
    assert len(prop2["proposals"]) == 1
    p = prop2["proposals"][0]
    assert p["operation"] == "partial_payment"
    assert p["after"]["amount_or_quantity"] == "₹3,000"

    # Cross-org isolation: Org B attempting to mutate Org A commitment must be skipped!
    v_other = VisitRecord(
        organization_id=org_b.id,
        executive_id=user_b.id,
        visit_date=today,
        status="draft",
    )
    db_session.add(v_other)
    db_session.flush()
    cross_res = apply_reconciliation_decisions(
        db_session,
        visit=v_other,
        actor_user_id=user_b.id,
        decisions=[
            {
                "operation": "fulfill_commitment",
                "entity_id": str(comm.id),
                "related_task_id": str(task.id),
            }
        ],
    )
    assert cross_res["applied_count"] == 0
    db_session.refresh(comm)
    assert comm.status == "overdue"

    # Apply partial payment in Org A
    res2 = apply_reconciliation_decisions(
        db_session,
        visit=v2,
        actor_user_id=user_a.id,
        decisions=[
            {
                "operation": "partial_payment",
                "entity_id": str(comm.id),
                "related_task_id": str(task.id),
                "new_amount_or_quantity": "₹3,000",
                "received_amount": 2000.0,
                "new_due_date": next_mon,
            }
        ],
        auto_commit=True,
    )
    assert res2["applied_count"] == 1
    db_session.refresh(comm)
    db_session.refresh(task)
    assert comm.amount_or_quantity == "₹3,000"
    assert "₹5,000" in comm.description  # Original amount preserved
    assert task.due_date.isoformat() == next_mon

    # Visit 3: Remaining ₹3,000 cleared
    v3 = VisitRecord(
        organization_id=org_a.id,
        executive_id=user_a.id,
        customer_id=cust.id,
        visit_date=today + timedelta(days=3),
        visit_category="collection",
        status="needs_review",
    )
    db_session.add(v3)
    db_session.flush()
    db_session.add(
        AIReport(
            organization_id=org_a.id,
            visit_id=v3.id,
            schema_version="2.0",
            source_mode="manual_entry",
            model_name="manual-entry",
            structured_json={
                "visit_summary": {"summary": "Sharma General Store cleared the remaining ₹3,000."},
                "payment_details": [{"amount": "₹3,000", "status": "received"}],
            },
        )
    )
    db_session.commit()

    prop3 = build_reconciliation_proposals(db_session, visit=v3)
    assert prop3["proposals"][0]["operation"] == "fulfill_commitment"
    apply_reconciliation_decisions(
        db_session,
        visit=v3,
        actor_user_id=user_a.id,
        decisions=[
            {
                "operation": "fulfill_commitment",
                "entity_id": str(comm.id),
                "related_task_id": str(task.id),
                "amount_or_quantity": "₹0 (cleared)",
            }
        ],
        auto_commit=True,
    )
    db_session.refresh(comm)
    db_session.refresh(task)
    assert comm.status == "completed"
    assert task.status == "completed"
    audits = db_session.query(AuditLog).filter(AuditLog.entity_id == str(comm.id)).all()
    assert len(audits) == 2

    # Ambiguous match guard: 2 open payment commitments must flag_ambiguous instead of auto-merge
    v4a = VisitRecord(organization_id=org_a.id, executive_id=user_a.id, customer_id=cust.id, visit_date=today, status="confirmed")
    v4b = VisitRecord(organization_id=org_a.id, executive_id=user_a.id, customer_id=cust.id, visit_date=today, status="confirmed")
    db_session.add_all([v4a, v4b])
    db_session.flush()
    db_session.add_all([
        Commitment(organization_id=org_a.id, visit_id=v4a.id, customer_id=cust.id, owner_type="customer", commitment_type="payment", description="Inv 1", amount_or_quantity="₹1,000", status="pending"),
        Commitment(organization_id=org_a.id, visit_id=v4b.id, customer_id=cust.id, owner_type="customer", commitment_type="payment", description="Inv 2", amount_or_quantity="₹2,000", status="pending"),
    ])
    v5 = VisitRecord(organization_id=org_a.id, executive_id=user_a.id, customer_id=cust.id, visit_date=today, status="needs_review")
    db_session.add(v5)
    db_session.flush()
    db_session.add(AIReport(
        organization_id=org_a.id,
        visit_id=v5.id,
        schema_version="2.0",
        source_mode="manual_entry",
        model_name="manual-entry",
        structured_json={"visit_summary": {"summary": "Paid ₹1,000"}, "payment_details": [{"amount": "₹1,000", "status": "received"}]},
    ))
    db_session.commit()
    ambig = build_reconciliation_proposals(db_session, visit=v5)
    assert ambig["proposals"][0]["operation"] == "flag_ambiguous"
    assert ambig["proposals"][0]["requires_manual_choice"] is True


def test_effort_metrics_baseline_and_exports_rbac(client: TestClient):
    org = register_org(client, email="v3mgr@test.com", org_name="V3 Org")
    headers = auth_headers(org["access_token"])

    # No baseline set -> savings MUST be None (never fabricated)
    m0 = client.get("/api/v1/analytics/effort-metrics", headers=headers)
    assert m0.status_code == 200
    assert m0.json()["time_saved_minutes_per_report"] is None

    # Create & confirm a visit with industry_details
    visit = client.post("/api/v1/visits", headers=headers, json={"visit_category": "inspection"}).json()
    vid = visit["id"]
    payload = {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": "Admin User",
            "customer_name": "Apex Cold Storage",
            "visit_date": today_local().isoformat(),
            "visit_category": "inspection",
        },
        "visit_summary": {"summary": "Inspected roof seepage in cold storage block A."},
        "industry_details": {
            "insurance": {
                "site_or_property": "Block A",
                "claim_or_policy_ref": "POL-7788",
                "documents_pending": ["Survey estimate"],
                "observation_basis": "mixed",
            }
        },
    }
    client.post(f"/api/v1/visits/{vid}/manual-report", headers=headers, json={"structured_json": payload})
    client.post(
        f"/api/v1/visits/{vid}/confirm",
        headers=headers,
        json={"structured_json": payload, "create_new_customer": True, "new_customer_name": "Apex Cold Storage"},
    )

    # Set measured manual baseline
    b = client.put(
        "/api/v1/analytics/effort-baseline",
        headers=headers,
        json={"manual_baseline_minutes": 10.0, "baseline_notes": "Measured 5 manual reports"},
    )
    assert b.status_code == 200
    assert b.json()["manual_baseline_minutes"] == 10.0

    # Export JSON & CSV
    exp_json = client.get("/api/v1/exports/visits?format=json&confirmed_only=true", headers=headers)
    assert exp_json.status_code == 200
    body = exp_json.json()
    assert body["count"] == 1
    assert body["visits"][0]["industry_details"]["insurance"]["claim_or_policy_ref"] == "POL-7788"

    exp_csv = client.get("/api/v1/exports/visits?format=csv&confirmed_only=true", headers=headers)
    assert exp_csv.status_code == 200
    assert "text/csv" in exp_csv.headers["content-type"]
    assert "POL-7788" in exp_csv.text
