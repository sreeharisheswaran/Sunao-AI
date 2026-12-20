"""Idempotent opt-in seed script for local development and evaluation.

Run with:
    python -m app.db.seed

All sample visit reports created by this script are explicitly marked with
`source_mode = "seeded_demo"` so they are never confused with live OpenAI outputs.
"""

import os
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import (
    AIReport,
    ActionItem,
    AuditLog,
    Commitment,
    Customer,
    CustomerLocation,
    FollowUpMessage,
    Notification,
    Organization,
    Team,
    Transcription,
    User,
    VisitRecord,
)
from app.db.session import SessionLocal


def _normalize(name: str) -> str:
    return " ".join(name.lower().strip().split())


def seed_database(db: Session) -> dict[str, object]:
    existing_org = db.scalar(select(Organization).where(Organization.slug == "apex-field-ops"))
    if existing_org:
        return {"status": "skipped", "reason": "Demo organization already exists."}

    demo_password = os.getenv("DEMO_SEED_PASSWORD", "FieldVoice@123")
    today = date.today()
    now = datetime.now(timezone.utc)

    org = Organization(
        name="Apex Field Operations",
        slug="apex-field-ops",
        industry="fmcg",
        audio_retention_days=90,
        transcript_retention_days=365,
        settings_json={"default_language": "hinglish", "is_demo_seed": True},
    )
    db.add(org)
    db.flush()

    team_fmcg = Team(organization_id=org.id, name="North Metro FMCG Team", region="Delhi NCR")
    team_health = Team(
        organization_id=org.id, name="Healthcare & Inspections", region="Mumbai & West"
    )
    db.add_all([team_fmcg, team_health])
    db.flush()

    admin = User(
        organization_id=org.id,
        email="admin@fieldvoice.demo",
        full_name="Arjun Kapoor",
        password_hash=hash_password(demo_password),
        role="admin",
        phone="+91-9810001001",
        preferred_language="english",
    )
    manager = User(
        organization_id=org.id,
        team_id=team_fmcg.id,
        email="manager@fieldvoice.demo",
        full_name="Priya Mehta",
        password_hash=hash_password(demo_password),
        role="manager",
        phone="+91-9810001002",
        preferred_language="hinglish",
    )
    ravi = User(
        organization_id=org.id,
        team_id=team_fmcg.id,
        email="ravi@fieldvoice.demo",
        full_name="Ravi Verma",
        password_hash=hash_password(demo_password),
        role="field_executive",
        phone="+91-9810001003",
        preferred_language="hinglish",
    )
    ananya = User(
        organization_id=org.id,
        team_id=team_health.id,
        email="ananya@fieldvoice.demo",
        full_name="Ananya Nair",
        password_hash=hash_password(demo_password),
        role="field_executive",
        phone="+91-9810001004",
        preferred_language="english",
    )
    db.add_all([admin, manager, ravi, ananya])
    db.flush()

    team_fmcg.manager_id = manager.id
    team_health.manager_id = manager.id

    customers_spec = [
        (
            "Sharma General Store",
            "retail_shop",
            "Ramesh Sharma",
            "+91-9820011223",
            "ramesh@sharmastore.example",
            "Shop 14, Sector 18 Market",
            "Noida",
            team_fmcg.id,
            ravi.id,
        ),
        (
            "Patel Supermart",
            "retail_shop",
            "Kiran Patel",
            "+91-9820011445",
            "kiran@patelsupermart.example",
            "42 Linking Road",
            "Mumbai",
            team_fmcg.id,
            ravi.id,
        ),
        (
            "Apollo Care Pharmacy",
            "pharmacy",
            "Suresh Iyer",
            "+91-9820022334",
            "pharmacy@apollocare.example",
            "78 MG Road",
            "Bengaluru",
            team_health.id,
            ananya.id,
        ),
        (
            "Dr. Meera Nair Clinic",
            "doctor",
            "Dr. Meera Nair",
            "+91-9820033445",
            "clinic@drmeera.example",
            "12 Indiranagar 100ft Rd",
            "Bengaluru",
            team_health.id,
            ananya.id,
        ),
        (
            "SafeGuard Auto Yard",
            "insurance_site",
            "Vikram Joshi",
            "+91-9820044556",
            "claims@safeguardyard.example",
            "Plot 9, Industrial Area Phase 2",
            "Pune",
            team_health.id,
            ananya.id,
        ),
    ]
    customers: list[Customer] = []
    for name, ctype, contact, phone, email, addr, city, tid, exec_id in customers_spec:
        c = Customer(
            organization_id=org.id,
            team_id=tid,
            assigned_executive_id=exec_id,
            name=name,
            normalized_name=_normalize(name),
            customer_type=ctype,
            contact_person=contact,
            phone=phone,
            email=email,
            address=addr,
            city=city,
        )
        db.add(c)
        db.flush()
        db.add(
            CustomerLocation(
                organization_id=org.id,
                customer_id=c.id,
                label="Primary Location",
                address=addr,
                city=city,
                is_primary=True,
            )
        )
        customers.append(c)

    sharma, patel, apollo, dr_meera, safeguard = customers

    # Seeded Visit 1 — Hinglish FMCG visit (Sharma General Store)
    v1 = VisitRecord(
        organization_id=org.id,
        team_id=team_fmcg.id,
        executive_id=ravi.id,
        customer_id=sharma.id,
        visit_date=today,
        visit_time="10:15",
        visit_category="sales_visit",
        status="confirmed",
        source_type="manual_transcript",
        location_text="Sector 18 Market, Noida",
        confirmed_at=now - timedelta(hours=2),
        confirmed_by_id=ravi.id,
    )
    db.add(v1)
    db.flush()

    t1 = Transcription(
        organization_id=org.id,
        visit_id=v1.id,
        provider="seeded_demo",
        model_name="seeded-sample-data",
        detected_language="Hinglish",
        raw_text=(
            "Aaj Sharma General Store visit kiya. Shopkeeper ne bola ki last order ka payment "
            "pending hai. Maine unko bataya ki payment kal tak clear ho jayega. Unhone 20 cartons "
            "ka next order confirm kiya hai, delivery Friday tak chahiye."
        ),
    )
    db.add(t1)
    db.flush()

    r1_json = {
        "schema_version": "1.0",
        "visit_information": {
            "employee_name": "Ravi Verma",
            "customer_name": "Sharma General Store",
            "customer_type_hint": "retail_shop",
            "visit_date": today.isoformat(),
            "visit_time": "10:15",
            "location": "Sector 18 Market, Noida",
            "visit_category": "sales_visit",
        },
        "visit_summary": {
            "summary": "Visited Sharma General Store regarding pending payment and next order. Customer confirmed an order for 20 cartons with delivery requested by Friday.",
            "main_discussion_points": [
                "Pending payment from last order raised by shopkeeper.",
                "Employee committed to clearing/reconciling payment by tomorrow.",
                "Customer confirmed next order of 20 cartons.",
            ],
            "customer_feedback": "Ready to place next order once pending payment is tracked.",
        },
        "customer_requirements": {
            "products_or_services_requested": ["20 cartons (exact SKU not provided)"],
            "issues_or_complaints": ["Last order payment is still pending"],
            "special_requirements": ["Delivery required by Friday"],
        },
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "payment",
                "description": "Ensure last order pending payment is cleared/resolved.",
                "amount_or_quantity": "Not provided",
                "due_date_iso": (today + timedelta(days=1)).isoformat(),
                "due_date_raw": "kal tak",
                "confidence": "confirmed",
            },
            {
                "owner_type": "customer",
                "commitment_type": "order",
                "description": "Confirmed next order of 20 cartons.",
                "amount_or_quantity": "20 cartons",
                "due_date_iso": (today + timedelta(days=3)).isoformat(),
                "due_date_raw": "Friday tak",
                "confidence": "confirmed",
            },
        ],
        "business_opportunities": {
            "potential_orders": ["20 cartons confirmed order"],
            "sales_opportunities": ["Confirm SKU mix for repeat monthly replenishment"],
            "upselling_or_cross_selling": ["Not provided"],
        },
        "action_items": [
            {
                "title": "Follow up on pending payment clearance",
                "description": "Coordinate with finance to clear/verify last order payment as promised.",
                "responsible_person": "Ravi Verma",
                "responsible_role": "employee",
                "due_date_iso": (today + timedelta(days=1)).isoformat(),
                "due_date_raw": "kal tak",
                "priority": "urgent",
                "confidence": "confirmed",
            },
            {
                "title": "Schedule dispatch of 20 cartons",
                "description": "Confirm product SKUs and book delivery before Friday.",
                "responsible_person": "Ravi Verma",
                "responsible_role": "employee",
                "due_date_iso": (today + timedelta(days=3)).isoformat(),
                "due_date_raw": "Friday tak",
                "priority": "high",
                "confidence": "confirmed",
            },
        ],
        "follow_up": {
            "next_follow_up_date_iso": (today + timedelta(days=1)).isoformat(),
            "next_follow_up_date_raw": "tomorrow",
            "purpose": "Confirm payment clearance and SKU breakdown for the 20-carton order.",
            "suggested_channel": "whatsapp",
        },
        "important_warnings": {
            "pending_payments": ["Last order payment pending (amount not provided)"],
            "missed_commitments": [],
            "unresolved_complaints": [],
            "urgent_matters": ["Verify payment status before dispatching new 20-carton order."],
        },
        "detected_languages": ["Hinglish", "Hindi", "English"],
        "uncertain_or_unclear_items": [
            {
                "phrase": "last order ka payment pending",
                "reason": "Exact pending amount was not mentioned.",
                "clarification_question": "What is the exact pending payment amount and invoice number?",
            },
            {
                "phrase": "20 cartons ka next order",
                "reason": "Product SKU / variant was not specified.",
                "clarification_question": "Which product SKU(s) are included in the 20 cartons?",
            },
        ],
        "missing_fields": ["payment_amount", "product_sku"],
        "source_fact_grounding": [
            "last order ka payment pending hai",
            "payment kal tak clear ho jayega",
            "20 cartons ka next order confirm kiya hai, delivery Friday tak chahiye",
        ],
    }

    r1 = AIReport(
        organization_id=org.id,
        visit_id=v1.id,
        transcription_id=t1.id,
        source_mode="seeded_demo",
        model_name="seeded-sample-data",
        structured_json=r1_json,
        confirmed_json=r1_json,
        extraction_warnings_json=["Sample seeded record for demonstration."],
        clarification_questions_json=r1_json["uncertain_or_unclear_items"],
        is_confirmed=True,
        confirmed_by_id=ravi.id,
        confirmed_at=now - timedelta(hours=2),
    )
    db.add(r1)
    db.flush()

    db.add_all(
        [
            Commitment(
                organization_id=org.id,
                visit_id=v1.id,
                customer_id=sharma.id,
                report_id=r1.id,
                owner_type="employee",
                commitment_type="payment",
                description="Ensure last order pending payment is cleared/resolved.",
                amount_or_quantity="Not provided",
                due_date=today + timedelta(days=1),
                due_date_raw="kal tak",
                status="pending",
                confidence="confirmed",
            ),
            Commitment(
                organization_id=org.id,
                visit_id=v1.id,
                customer_id=sharma.id,
                report_id=r1.id,
                owner_type="customer",
                commitment_type="order",
                description="Confirmed next order of 20 cartons.",
                amount_or_quantity="20 cartons",
                due_date=today + timedelta(days=3),
                due_date_raw="Friday tak",
                status="pending",
                confidence="confirmed",
            ),
            ActionItem(
                organization_id=org.id,
                visit_id=v1.id,
                customer_id=sharma.id,
                report_id=r1.id,
                assigned_to_user_id=ravi.id,
                title="Follow up on pending payment clearance",
                description="Coordinate with finance to verify last order payment as promised.",
                responsible_person="Ravi Verma",
                responsible_role="employee",
                due_date=today + timedelta(days=1),
                due_date_raw="kal tak",
                priority="urgent",
                status="pending",
                confidence="confirmed",
            ),
            ActionItem(
                organization_id=org.id,
                visit_id=v1.id,
                customer_id=sharma.id,
                report_id=r1.id,
                assigned_to_user_id=ravi.id,
                title="Schedule dispatch of 20 cartons",
                description="Confirm product SKUs and book delivery before Friday.",
                responsible_person="Ravi Verma",
                responsible_role="employee",
                due_date=today + timedelta(days=3),
                due_date_raw="Friday tak",
                priority="high",
                status="pending",
                confidence="confirmed",
            ),
            FollowUpMessage(
                organization_id=org.id,
                visit_id=v1.id,
                customer_id=sharma.id,
                created_by_id=ravi.id,
                channel="whatsapp",
                language="english",
                tone="friendly",
                body=(
                    "Hello Sharma Ji,\n\n"
                    "Thank you for today's discussion. As discussed, your order for 20 cartons "
                    "has been noted, and we will coordinate the delivery by Friday.\n\n"
                    "We will also ensure that the pending payment update is shared by tomorrow.\n\n"
                    "Thank you!"
                ),
                model_name="seeded-sample-data",
                status="draft",
            ),
        ]
    )

    # Seeded Visit 2 — Overdue payment & complaint (Patel Supermart)
    v2 = VisitRecord(
        organization_id=org.id,
        team_id=team_fmcg.id,
        executive_id=ravi.id,
        customer_id=patel.id,
        visit_date=today - timedelta(days=4),
        visit_time="15:30",
        visit_category="complaint",
        status="confirmed",
        source_type="manual_transcript",
        location_text="Linking Road, Mumbai",
        confirmed_at=now - timedelta(days=4),
        confirmed_by_id=ravi.id,
    )
    db.add(v2)
    db.flush()

    r2_json = {
        "schema_version": "1.0",
        "visit_information": {
            "employee_name": "Ravi Verma",
            "customer_name": "Patel Supermart",
            "customer_type_hint": "retail_shop",
            "visit_date": (today - timedelta(days=4)).isoformat(),
            "visit_time": "15:30",
            "location": "Linking Road, Mumbai",
            "visit_category": "complaint",
        },
        "visit_summary": {
            "summary": "Customer reported 3 damaged cartons from previous shipment and asked for replacement before weekend.",
            "main_discussion_points": ["3 cartons damaged in transit", "Pending invoice Rs. 18,500"],
            "customer_feedback": "Satisfied with product demand but frustrated by packaging damage.",
        },
        "customer_requirements": {
            "products_or_services_requested": ["Replacement for 3 damaged cartons"],
            "issues_or_complaints": ["3 cartons arrived crushed in transit"],
            "special_requirements": ["Double-wrapped pallet on next delivery"],
        },
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "delivery",
                "description": "Replace 3 damaged cartons.",
                "amount_or_quantity": "3 cartons",
                "due_date_iso": (today - timedelta(days=2)).isoformat(),
                "due_date_raw": "in 2 days",
                "confidence": "confirmed",
            }
        ],
        "business_opportunities": {
            "potential_orders": ["End-cap festive display expansion"],
            "sales_opportunities": ["Pitch seasonal gift packs"],
            "upselling_or_cross_selling": ["Cross-sell beverage line"],
        },
        "action_items": [
            {
                "title": "Approve replacement credit note for Patel Supermart",
                "description": "Issue credit note for 3 damaged cartons and arrange replacement.",
                "responsible_person": "Priya Mehta",
                "responsible_role": "manager",
                "due_date_iso": (today - timedelta(days=1)).isoformat(),
                "due_date_raw": "before weekend",
                "priority": "urgent",
                "confidence": "confirmed",
            }
        ],
        "follow_up": {
            "next_follow_up_date_iso": (today - timedelta(days=1)).isoformat(),
            "next_follow_up_date_raw": "3 days later",
            "purpose": "Confirm replacement delivery and settle pending Rs. 18,500 invoice.",
            "suggested_channel": "whatsapp",
        },
        "important_warnings": {
            "pending_payments": ["Rs. 18,500 invoice pending"],
            "missed_commitments": ["3-carton replacement deadline passed"],
            "unresolved_complaints": ["Transit damage complaint unresolved"],
            "urgent_matters": ["Escalate warehouse packaging check"],
        },
        "detected_languages": ["English"],
        "uncertain_or_unclear_items": [],
        "missing_fields": [],
        "source_fact_grounding": [],
    }
    r2 = AIReport(
        organization_id=org.id,
        visit_id=v2.id,
        source_mode="seeded_demo",
        model_name="seeded-sample-data",
        structured_json=r2_json,
        confirmed_json=r2_json,
        is_confirmed=True,
        confirmed_by_id=ravi.id,
        confirmed_at=now - timedelta(days=4),
    )
    db.add(r2)
    db.flush()
    db.add_all(
        [
            Commitment(
                organization_id=org.id,
                visit_id=v2.id,
                customer_id=patel.id,
                report_id=r2.id,
                owner_type="employee",
                commitment_type="delivery",
                description="Replace 3 damaged cartons.",
                amount_or_quantity="3 cartons",
                due_date=today - timedelta(days=2),
                due_date_raw="in 2 days",
                status="overdue",
                confidence="confirmed",
            ),
            ActionItem(
                organization_id=org.id,
                visit_id=v2.id,
                customer_id=patel.id,
                report_id=r2.id,
                assigned_to_user_id=manager.id,
                title="Approve replacement credit note for Patel Supermart",
                description="Issue credit note for 3 damaged cartons.",
                responsible_person="Priya Mehta",
                responsible_role="manager",
                due_date=today - timedelta(days=1),
                due_date_raw="before weekend",
                priority="urgent",
                status="overdue",
                confidence="confirmed",
            ),
        ]
    )

    # Seeded Visit 3 — Pharma doctor call (completed action item)
    v3 = VisitRecord(
        organization_id=org.id,
        team_id=team_health.id,
        executive_id=ananya.id,
        customer_id=dr_meera.id,
        visit_date=today - timedelta(days=1),
        visit_time="11:45",
        visit_category="doctor_call",
        status="confirmed",
        source_type="manual_transcript",
        location_text="Indiranagar, Bengaluru",
        confirmed_at=now - timedelta(days=1),
        confirmed_by_id=ananya.id,
    )
    db.add(v3)
    db.flush()
    r3_json = {
        "schema_version": "1.0",
        "visit_information": {
            "employee_name": "Ananya Nair",
            "customer_name": "Dr. Meera Nair Clinic",
            "customer_type_hint": "doctor",
            "visit_date": (today - timedelta(days=1)).isoformat(),
            "visit_time": "11:45",
            "location": "Indiranagar, Bengaluru",
            "visit_category": "doctor_call",
        },
        "visit_summary": {
            "summary": "Shared updated clinical dosage brochure for CardioCare tablets and left sample packs.",
            "main_discussion_points": ["Dosage update reviewed", "Requested pediatric leaflet"],
            "customer_feedback": "Positive response on tolerability profile.",
        },
        "customer_requirements": {
            "products_or_services_requested": ["Pediatric dosing PDF"],
            "issues_or_complaints": [],
            "special_requirements": ["Email preferred over calls during clinic hours"],
        },
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "document",
                "description": "Email pediatric dosing PDF.",
                "amount_or_quantity": "1 PDF brochure",
                "due_date_iso": today.isoformat(),
                "due_date_raw": "tomorrow",
                "confidence": "confirmed",
            }
        ],
        "business_opportunities": {
            "potential_orders": ["Potential increase in monthly CardioCare prescriptions"],
            "sales_opportunities": ["Introduce companion diagnostic kit"],
            "upselling_or_cross_selling": ["Not provided"],
        },
        "action_items": [
            {
                "title": "Send pediatric dosing PDF to Dr. Meera Nair",
                "description": "Email approved medical brochure.",
                "responsible_person": "Ananya Nair",
                "responsible_role": "employee",
                "due_date_iso": today.isoformat(),
                "due_date_raw": "tomorrow",
                "priority": "medium",
                "confidence": "confirmed",
            }
        ],
        "follow_up": {
            "next_follow_up_date_iso": (today + timedelta(days=7)).isoformat(),
            "next_follow_up_date_raw": "next week",
            "purpose": "Gather feedback on CardioCare patient starter kits.",
            "suggested_channel": "email",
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
        "source_fact_grounding": [],
    }
    r3 = AIReport(
        organization_id=org.id,
        visit_id=v3.id,
        source_mode="seeded_demo",
        model_name="seeded-sample-data",
        structured_json=r3_json,
        confirmed_json=r3_json,
        is_confirmed=True,
        confirmed_by_id=ananya.id,
        confirmed_at=now - timedelta(days=1),
    )
    db.add(r3)
    db.flush()
    db.add(
        ActionItem(
            organization_id=org.id,
            visit_id=v3.id,
            customer_id=dr_meera.id,
            report_id=r3.id,
            assigned_to_user_id=ananya.id,
            title="Send pediatric dosing PDF to Dr. Meera Nair",
            description="Email approved medical brochure.",
            responsible_person="Ananya Nair",
            responsible_role="employee",
            due_date=today,
            due_date_raw="tomorrow",
            priority="medium",
            status="completed",
            confidence="confirmed",
            completed_at=now - timedelta(hours=3),
        )
    )

    # Seeded Visit 4 — Insurance site inspection needing review
    v4 = VisitRecord(
        organization_id=org.id,
        team_id=team_health.id,
        executive_id=ananya.id,
        customer_id=safeguard.id,
        visit_date=today,
        visit_time="09:00",
        visit_category="inspection",
        status="needs_review",
        source_type="manual_transcript",
        location_text="Industrial Area Phase 2, Pune",
    )
    db.add(v4)
    db.flush()
    r4_json = {
        "schema_version": "1.0",
        "visit_information": {
            "employee_name": "Ananya Nair",
            "customer_name": "SafeGuard Auto Yard",
            "customer_type_hint": "insurance_site",
            "visit_date": today.isoformat(),
            "visit_time": "09:00",
            "location": "Industrial Area Phase 2, Pune",
            "visit_category": "inspection",
        },
        "visit_summary": {
            "summary": "Inspected warehouse shed B after waterlogging report. Site supervisor requested claim photo verification.",
            "main_discussion_points": ["Roof drainage blockage observed", "Stock checklist pending"],
            "customer_feedback": "Cooperative site team; requested fast survey turnaround.",
        },
        "customer_requirements": {
            "products_or_services_requested": ["Survey verification receipt"],
            "issues_or_complaints": ["Roof seepage near west wall"],
            "special_requirements": ["Submit signed gate pass with claim dossier"],
        },
        "commitments_made": [
            {
                "owner_type": "customer",
                "commitment_type": "document",
                "description": "Share signed inventory damage sheet.",
                "amount_or_quantity": "Not provided",
                "due_date_iso": (today + timedelta(days=2)).isoformat(),
                "due_date_raw": "in 2 days",
                "confidence": "confirmed",
            }
        ],
        "business_opportunities": {
            "potential_orders": ["Not provided"],
            "sales_opportunities": ["Recommend preventive monsoon inspection policy rider"],
            "upselling_or_cross_selling": ["Not provided"],
        },
        "action_items": [
            {
                "title": "Collect signed inventory damage sheet",
                "description": "Confirm inventory count with Vikram Joshi.",
                "responsible_person": "Ananya Nair",
                "responsible_role": "employee",
                "due_date_iso": (today + timedelta(days=2)).isoformat(),
                "due_date_raw": "in 2 days",
                "priority": "high",
                "confidence": "confirmed",
            }
        ],
        "follow_up": {
            "next_follow_up_date_iso": (today + timedelta(days=2)).isoformat(),
            "next_follow_up_date_raw": "in 2 days",
            "purpose": "Verify received damage sheet and close claim report.",
            "suggested_channel": "email",
        },
        "important_warnings": {
            "pending_payments": [],
            "missed_commitments": [],
            "unresolved_complaints": ["Roof seepage risk remains active"],
            "urgent_matters": ["Pending review before submitting insurance survey"],
        },
        "detected_languages": ["English"],
        "uncertain_or_unclear_items": [],
        "missing_fields": ["claim_reference_number"],
        "source_fact_grounding": [],
    }
    db.add(
        AIReport(
            organization_id=org.id,
            visit_id=v4.id,
            source_mode="seeded_demo",
            model_name="seeded-sample-data",
            structured_json=r4_json,
            extraction_warnings_json=["Sample seeded record awaiting confirmation."],
            is_confirmed=False,
        )
    )

    # Seed notifications & audit log
    db.add_all(
        [
            Notification(
                organization_id=org.id,
                user_id=manager.id,
                visit_id=v2.id,
                type="overdue_commitment",
                title="Overdue replacement at Patel Supermart",
                message="3-carton replacement promised by Ravi Verma passed its deadline.",
                severity="urgent",
            ),
            Notification(
                organization_id=org.id,
                user_id=ravi.id,
                visit_id=v1.id,
                type="report_ready",
                title="Follow-up draft ready for Sharma General Store",
                message="Review and approve the WhatsApp draft before sharing with Ramesh Sharma.",
                severity="info",
            ),
            AuditLog(
                organization_id=org.id,
                actor_user_id=admin.id,
                entity_type="organization",
                entity_id=str(org.id),
                action="seed_initialized",
                summary="Initialized demo organization with clearly labeled sample records.",
                after_json={"organization": org.name, "users": 4, "customers": 5, "visits": 4},
            ),
        ]
    )

    # Also ensure unused import is not flagged
    _ = (apollo, time)
    db.commit()
    return {
        "status": "seeded",
        "organization": org.name,
        "users": [admin.email, manager.email, ravi.email, ananya.email],
        "password_env": "DEMO_SEED_PASSWORD (default: FieldVoice@123)",
    }


def main() -> None:
    db = SessionLocal()
    try:
        result = seed_database(db)
        print(result)
    finally:
        db.close()


if __name__ == "__main__":
    main()
