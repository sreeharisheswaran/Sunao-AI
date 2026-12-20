"""Isolated Hackathon Demo Environment generator (5 employees, 22 customers, rich history).

Strict isolation guarantee:
- Creates/resets ONLY the organization with `slug == "sunao-hackathon-demo"` and `is_demo == True`.
- Never touches, reads, or overwrites any real customer organization!
"""

import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.timezone import today_local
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
from app.services.customer_matching import normalize_customer_name
from app.services.report_quality import evaluate_report_quality
from app.schemas.report import VisitReportSchema

DEMO_ORG_SLUG = "sunao-hackathon-demo"


def _demo_password() -> str:
    return os.getenv("DEMO_SEED_PASSWORD", "SunaoDemo@123")


def reset_and_populate_demo_org(db: Session) -> Organization:
    """Delete and cleanly rebuild ONLY the isolated demo organization."""
    existing = db.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if existing:
        if not existing.is_demo:
            raise RuntimeError("Refusing to reset a non-demo organization.")
        # Cascade delete wipes only demo org rows
        db.execute(delete(Organization).where(Organization.id == existing.id))
        db.flush()

    today = today_local()
    now = datetime.now(timezone.utc)
    pw_hash = hash_password(_demo_password())

    org = Organization(
        name="Sunao Demo Enterprises (Hackathon Sandbox)",
        slug=DEMO_ORG_SLUG,
        industry="fmcg",
        audio_retention_days=30,
        transcript_retention_days=90,
        is_demo=True,
        settings_json={"default_language": "hinglish", "is_hackathon_demo": True},
    )
    db.add(org)
    db.flush()

    t_north = Team(organization_id=org.id, name="North FMCG Squad", region="Delhi NCR")
    t_west = Team(organization_id=org.id, name="West Pharma & Survey", region="Mumbai & Pune")
    db.add_all([t_north, t_west])
    db.flush()

    # 5 sample employees (1 Admin, 1 Manager, 3 Field Executives)
    admin = User(
        organization_id=org.id,
        email="demo.admin@sunao.ai",
        full_name="Arjun Kapoor",
        password_hash=pw_hash,
        role="admin",
        phone="+91-9811100001",
        preferred_language="english",
    )
    manager = User(
        organization_id=org.id,
        team_id=t_north.id,
        email="demo.manager@sunao.ai",
        full_name="Priya Mehta",
        password_hash=pw_hash,
        role="manager",
        phone="+91-9811100002",
        preferred_language="hinglish",
    )
    ravi = User(
        organization_id=org.id,
        team_id=t_north.id,
        email="demo.ravi@sunao.ai",
        full_name="Ravi Verma",
        password_hash=pw_hash,
        role="field_executive",
        phone="+91-9811100003",
        preferred_language="hinglish",
    )
    ananya = User(
        organization_id=org.id,
        team_id=t_west.id,
        email="demo.ananya@sunao.ai",
        full_name="Ananya Nair",
        password_hash=pw_hash,
        role="field_executive",
        phone="+91-9811100004",
        preferred_language="english",
    )
    kabir = User(
        organization_id=org.id,
        team_id=t_north.id,
        email="demo.kabir@sunao.ai",
        full_name="Kabir Deshmukh",
        password_hash=pw_hash,
        role="field_executive",
        phone="+91-9811100005",
        preferred_language="hinglish",
    )
    db.add_all([admin, manager, ravi, ananya, kabir])
    db.flush()
    t_north.manager_id = manager.id
    t_west.manager_id = manager.id

    # 22 realistic sample customers
    customer_specs = [
        ("Sharma Traders", "retail_shop", "Ramesh Sharma", "Noida", ravi),
        ("Gupta Kirana Mart", "retail_shop", "Suresh Gupta", "Ghaziabad", ravi),
        ("Patel Supermart", "retail_shop", "Kiran Patel", "Mumbai", kabir),
        ("Ganesh Sweet Shop", "retail_shop", "Mahesh Joshi", "Delhi", ravi),
        ("Modern Bazaar Express", "retail_shop", "Deepak Malhotra", "Gurugram", ravi),
        ("Verma Provisions", "retail_shop", "Ajay Verma", "Faridabad", kabir),
        ("Kisan Wholesale Hub", "corporate", "Rajesh Yadav", "Noida", ravi),
        ("Bansal General Store", "retail_shop", "Nitin Bansal", "Delhi", kabir),
        ("Aggarwal Daily Needs", "retail_shop", "Mohan Aggarwal", "Gurugram", ravi),
        ("Metro Hypermarket", "corporate", "Sunita Rao", "Mumbai", kabir),
        ("Shree Ganesh Retail", "retail_shop", "Vinod Pawar", "Pune", kabir),
        ("Lakshmi Provision Mart", "retail_shop", "Karthik Iyer", "Bengaluru", ananya),
        ("Apollo Care Pharmacy", "pharmacy", "Suresh Iyer", "Bengaluru", ananya),
        ("LifeLine Medicos", "pharmacy", "Pooja Kulkarni", "Pune", ananya),
        ("Dr. Meera Nair Clinic", "doctor", "Dr. Meera Nair", "Bengaluru", ananya),
        ("City Neuro Clinic", "doctor", "Dr. Vivek Menon", "Mumbai", ananya),
        ("Wellness Hospital Pharmacy", "pharmacy", "Rekha Das", "Mumbai", ananya),
        ("SafeGuard Auto Yard", "insurance_site", "Vikram Joshi", "Pune", ananya),
        ("Shree Textiles Unit 2", "insurance_site", "Prakash Shah", "Surat", kabir),
        ("Apex Cold Storage", "insurance_site", "Rohan Kulkarni", "Nashik", kabir),
        ("Navkar Warehouse", "insurance_site", "Hitesh Jain", "Thane", ananya),
        ("Sunrise Mega Store", "retail_shop", "Asha Singh", "Delhi", ravi),
    ]
    cust_objs: dict[str, Customer] = {}
    for idx, (name, ctype, contact, city, owner) in enumerate(customer_specs):
        c = Customer(
            organization_id=org.id,
            team_id=owner.team_id,
            assigned_executive_id=owner.id,
            name=name,
            normalized_name=normalize_customer_name(name),
            customer_type=ctype,
            contact_person=contact,
            phone=f"+91-98200{10000 + idx}",
            email=f"contact{idx + 1}@demo-customer.example",
            address=f"Plot {idx + 4}, Commercial Market",
            city=city,
        )
        db.add(c)
        db.flush()
        db.add(
            CustomerLocation(
                organization_id=org.id,
                customer_id=c.id,
                label="Primary Location",
                address=c.address or "",
                city=city,
                is_primary=True,
            )
        )
        cust_objs[name] = c

    def add_demo_visit(
        *,
        customer_name: str,
        exec_user: User,
        day_offset: int,
        category: str,
        status: str,
        transcript: str,
        purpose: str,
        summary: str,
        order_qty: str | None = None,
        order_status: str = "confirmed",
        order_due_offset: int | None = None,
        payment_amt: str | None = None,
        payment_status: str = "pending",
        payment_due_offset: int | None = None,
        complaint: str | None = None,
        action_title: str | None = None,
        action_due_offset: int | None = None,
        action_status: str = "pending",
        action_priority: str = "medium",
        opportunity: str | None = None,
        observation: str | None = None,
    ) -> None:
        c = cust_objs[customer_name]
        v_date = today + timedelta(days=day_offset)
        if not c.last_visited_at or v_date > c.last_visited_at:
            c.last_visited_at = v_date

        v = VisitRecord(
            organization_id=org.id,
            team_id=exec_user.team_id,
            executive_id=exec_user.id,
            customer_id=c.id,
            visit_date=v_date,
            visit_time="11:15",
            visit_category=category,
            status=status,
            source_type="manual_transcript",
            location_text=c.city,
            confirmed_at=now - timedelta(days=abs(day_offset)) if status == "confirmed" else None,
            confirmed_by_id=exec_user.id if status == "confirmed" else None,
        )
        db.add(v)
        db.flush()

        t = Transcription(
            organization_id=org.id,
            visit_id=v.id,
            provider="seeded_demo",
            model_name="demo-sample-data",
            detected_language="Hinglish",
            raw_text=transcript,
        )
        db.add(t)
        db.flush()

        orders_list = []
        if order_qty:
            orders_list.append(
                {
                    "product": "Standard FMCG Mix" if category == "sales_visit" else "Product Line",
                    "quantity": order_qty,
                    "estimated_value": "Not provided",
                    "status": order_status,
                    "delivery_deadline_iso": (today + timedelta(days=order_due_offset)).isoformat()
                    if order_due_offset is not None
                    else None,
                    "delivery_deadline_raw": "Friday tak" if order_due_offset else "Not provided",
                    "confidence": "confirmed",
                }
            )

        payments_list = []
        if payment_amt or payment_due_offset is not None:
            payments_list.append(
                {
                    "amount": payment_amt or "Not provided",
                    "status": payment_status,
                    "expected_date_iso": (today + timedelta(days=payment_due_offset)).isoformat()
                    if payment_due_offset is not None
                    else None,
                    "expected_date_raw": "kal tak" if payment_due_offset == 1 else "Not provided",
                    "notes": "From visit transcript",
                    "confidence": "confirmed",
                }
            )

        comms_list = []
        if order_qty and order_status == "confirmed":
            comms_list.append(
                {
                    "owner_type": "customer",
                    "commitment_type": "order",
                    "description": f"Confirmed order of {order_qty}.",
                    "amount_or_quantity": order_qty,
                    "due_date_iso": (today + timedelta(days=order_due_offset)).isoformat()
                    if order_due_offset is not None
                    else None,
                    "due_date_raw": "Scheduled",
                    "confidence": "confirmed",
                }
            )
        if payment_amt or payment_due_offset is not None:
            comms_list.append(
                {
                    "owner_type": "customer",
                    "commitment_type": "payment",
                    "description": f"Payment clearance for {customer_name}.",
                    "amount_or_quantity": payment_amt or "Not provided",
                    "due_date_iso": (today + timedelta(days=payment_due_offset)).isoformat()
                    if payment_due_offset is not None
                    else None,
                    "due_date_raw": "Due date noted" if payment_due_offset is not None else "Not provided",
                    "confidence": "confirmed",
                }
            )

        actions_list = []
        if action_title:
            actions_list.append(
                {
                    "title": action_title,
                    "description": summary,
                    "responsible_person": exec_user.full_name,
                    "responsible_role": "employee",
                    "due_date_iso": (today + timedelta(days=action_due_offset)).isoformat()
                    if action_due_offset is not None
                    else None,
                    "due_date_raw": "Target set" if action_due_offset is not None else "Not provided",
                    "priority": action_priority,
                    "confidence": "confirmed",
                }
            )

        rep_dict = {
            "schema_version": "2.0",
            "visit_information": {
                "employee_name": exec_user.full_name,
                "customer_name": customer_name,
                "customer_type_hint": c.customer_type,
                "visit_date": v_date.isoformat(),
                "visit_time": "11:15",
                "location": c.city or "Not provided",
                "visit_category": category,
                "visit_purpose": purpose,
            },
            "visit_summary": {
                "summary": summary,
                "main_discussion_points": [purpose],
                "customer_feedback": "Cooperative" if not complaint else complaint,
                "business_observations": [observation] if observation else [],
            },
            "customer_requirements": {
                "products_or_services_requested": [order_qty] if order_qty else [],
                "issues_or_complaints": [complaint] if complaint else [],
                "special_requirements": [],
            },
            "orders": orders_list,
            "payment_details": payments_list,
            "commitments_made": comms_list,
            "business_opportunities": {
                "potential_orders": [opportunity] if opportunity else [],
                "sales_opportunities": [opportunity] if opportunity else [],
                "upselling_or_cross_selling": [],
            },
            "action_items": actions_list,
            "follow_up": {
                "next_follow_up_date_iso": (today + timedelta(days=action_due_offset)).isoformat()
                if action_due_offset is not None
                else None,
                "next_follow_up_date_raw": "Scheduled" if action_due_offset is not None else "Not provided",
                "purpose": action_title or "Routine follow-up",
                "suggested_channel": "whatsapp" if c.customer_type in {"retail_shop", "pharmacy"} else "email",
            },
            "important_warnings": {
                "pending_payments": [f"Payment pending: {payment_amt or 'amount unspecified'}"]
                if payment_status in {"pending", "overdue"} and (payment_amt or payment_due_offset is not None)
                else [],
                "missed_commitments": [],
                "unresolved_complaints": [complaint] if complaint else [],
                "urgent_matters": [complaint] if complaint else [],
            },
            "detected_languages": ["Hinglish"],
            "uncertain_or_unclear_items": [],
            "missing_fields": [],
            "source_fact_grounding": [transcript[:80]],
        }
        quality = evaluate_report_quality(
            VisitReportSchema.model_validate(rep_dict), has_linked_customer=True
        )
        rep = AIReport(
            organization_id=org.id,
            visit_id=v.id,
            transcription_id=t.id,
            schema_version="2.0",
            source_mode="seeded_demo",
            model_name="demo-sample-data",
            structured_json=rep_dict,
            confirmed_json=rep_dict if status == "confirmed" else None,
            extraction_warnings_json=["Clearly labeled demo sample record."],
            clarification_questions_json=quality["clarification_questions"],
            quality_check_json=quality,
            is_confirmed=(status == "confirmed"),
            confirmed_by_id=exec_user.id if status == "confirmed" else None,
            confirmed_at=now if status == "confirmed" else None,
        )
        db.add(rep)
        db.flush()

        for comm in comms_list:
            d = today + timedelta(days=payment_due_offset if comm["commitment_type"] == "payment" and payment_due_offset is not None else (order_due_offset or 3))
            c_st = "overdue" if d < today else "pending"
            if comm["commitment_type"] == "payment" and payment_status == "overdue":
                c_st = "overdue"
            db.add(
                Commitment(
                    organization_id=org.id,
                    visit_id=v.id,
                    customer_id=c.id,
                    report_id=rep.id,
                    owner_type=comm["owner_type"],
                    commitment_type=comm["commitment_type"],
                    description=comm["description"],
                    amount_or_quantity=comm["amount_or_quantity"],
                    due_date=d,
                    due_date_raw=comm["due_date_raw"],
                    status=c_st,
                    confidence="confirmed",
                )
            )
        if action_title:
            a_due = today + timedelta(days=action_due_offset) if action_due_offset is not None else None
            db.add(
                ActionItem(
                    organization_id=org.id,
                    visit_id=v.id,
                    customer_id=c.id,
                    report_id=rep.id,
                    assigned_to_user_id=exec_user.id,
                    title=action_title,
                    description=summary,
                    responsible_person=exec_user.full_name,
                    responsible_role="employee",
                    due_date=a_due,
                    priority=action_priority,
                    status=action_status,
                    completed_at=now if action_status == "completed" else None,
                    confidence="confirmed",
                )
            )

    # Rich realistic scenario matrix across TODAY, TOMORROW, PAST 14 DAYS, and OVERDUE!
    add_demo_visit(
        customer_name="Sharma Traders",
        exec_user=ravi,
        day_offset=0,
        category="sales_visit",
        status="confirmed",
        transcript="Aaj Sharma Traders gaya tha. 50 cartons ka order confirm hua hai. Payment Friday tak milega. Agle hafte phir visit karna hai.",
        purpose="Order booking & payment follow-up",
        summary="Confirmed 50 cartons order with Sharma Traders; payment expected by Friday; revisit next week.",
        order_qty="50 cartons",
        order_status="confirmed",
        order_due_offset=5,
        payment_amt="Rs. 45,000",
        payment_status="pending",
        payment_due_offset=0,
        action_title="Follow up on Sharma Traders dispatch & Friday payment",
        action_due_offset=1,
        action_priority="high",
        opportunity="Monthly repeat contract for 50 cartons",
        observation="Festive display shelf is expanding near checkout.",
    )
    add_demo_visit(
        customer_name="Ganesh Sweet Shop",
        exec_user=ravi,
        day_offset=0,
        category="sales_visit",
        status="needs_review",
        transcript="Aaj Ganesh Sweet Shop gaya tha, wo bol rahe hain ki kal se pehle 20 carton chahiye, payment jaldi denge.",
        purpose="Urgent restock order",
        summary="Customer requested 20 cartons before tomorrow. Payment timeline stated vaguely as 'soon'.",
        order_qty="20 cartons",
        order_status="confirmed",
        order_due_offset=1,
        payment_amt="Not provided",
        payment_status="pending",
        payment_due_offset=None,
        action_title="Confirm payment date & dispatch 20 cartons",
        action_due_offset=1,
        action_priority="urgent",
    )
    add_demo_visit(
        customer_name="Apollo Care Pharmacy",
        exec_user=ananya,
        day_offset=0,
        category="doctor_call",
        status="confirmed",
        transcript="Visited Apollo Care Pharmacy. Restocked 30 strips of CardioCare and confirmed follow-up tomorrow.",
        purpose="Pharmacy restock",
        summary="Confirmed 30 strips CardioCare replenishment.",
        order_qty="30 strips",
        order_status="confirmed",
        order_due_offset=2,
        action_title="Verify stock shelf placement at Apollo Care",
        action_due_offset=1,
        action_priority="medium",
        opportunity="Cross-sell vitamin starter packs",
    )
    add_demo_visit(
        customer_name="Patel Supermart",
        exec_user=kabir,
        day_offset=-5,
        category="complaint",
        status="confirmed",
        transcript="Patel Supermart ne bola 3 cartons damaged aaye the aur Rs 18500 invoice overdue hai.",
        purpose="Complaint resolution & collection",
        summary="3 cartons arrived damaged in transit. Rs. 18,500 invoice remains overdue pending replacement credit.",
        payment_amt="Rs. 18,500",
        payment_status="overdue",
        payment_due_offset=-3,
        complaint="3 cartons arrived crushed in previous shipment",
        action_title="Issue replacement credit note for Patel Supermart",
        action_due_offset=-2,
        action_status="overdue",
        action_priority="urgent",
    )
    add_demo_visit(
        customer_name="Verma Provisions",
        exec_user=kabir,
        day_offset=-7,
        category="collection",
        status="confirmed",
        transcript="Verma Provisions par Rs 24000 payment overdue hai, unhone promise kiya tha par clear nahi hua.",
        purpose="Overdue payment collection",
        summary="Rs. 24,000 collection missed promised date; needs manager escalation.",
        payment_amt="Rs. 24,000",
        payment_status="overdue",
        payment_due_offset=-4,
        action_title="Escalate overdue Rs. 24,000 invoice with Verma Provisions",
        action_due_offset=-1,
        action_status="overdue",
        action_priority="urgent",
    )
    add_demo_visit(
        customer_name="Modern Bazaar Express",
        exec_user=ravi,
        day_offset=-2,
        category="sales_visit",
        status="confirmed",
        transcript="Modern Bazaar ne 40 cartons confirm kiye hain, delivery agle Monday tak chahiye.",
        purpose="Quarterly replenishment",
        summary="Confirmed 40 cartons quarterly order.",
        order_qty="40 cartons",
        order_status="confirmed",
        order_due_offset=4,
        payment_amt="Rs. 36,000",
        payment_status="pending",
        payment_due_offset=0,
        action_title="Coordinate delivery slot with Modern Bazaar Express",
        action_due_offset=1,
        action_status="pending",
        action_priority="high",
        opportunity="Pilot end-cap promotional display",
    )
    add_demo_visit(
        customer_name="Dr. Meera Nair Clinic",
        exec_user=ananya,
        day_offset=-1,
        category="doctor_call",
        status="confirmed",
        transcript="Shared CardioCare dosage PDF with Dr. Meera Nair; positive feedback on starter packs.",
        purpose="Clinical detailing",
        summary="Reviewed clinical brochure; follow-up completed.",
        action_title="Send pediatric dosing PDF to Dr. Meera Nair",
        action_due_offset=-1,
        action_status="completed",
        action_priority="medium",
        opportunity="Increase monthly starter pack allocation",
    )
    add_demo_visit(
        customer_name="SafeGuard Auto Yard",
        exec_user=ananya,
        day_offset=-3,
        category="inspection",
        status="needs_review",
        transcript="Inspected warehouse shed B after waterlogging. Roof seepage active near west wall.",
        purpose="Insurance damage survey",
        summary="Observed roof seepage near west wall; signed loss sheet pending.",
        complaint="Active roof seepage risk near inventory racks",
        action_title="Collect signed inventory loss sheet from SafeGuard Auto Yard",
        action_due_offset=2,
        action_priority="high",
        observation="Recommend preventive monsoon inspection rider.",
    )
    add_demo_visit(
        customer_name="Gupta Kirana Mart",
        exec_user=ravi,
        day_offset=-4,
        category="sales_visit",
        status="confirmed",
        transcript="Gupta Kirana Mart ne 15 cartons repeat order diya, delivery done.",
        purpose="Routine order",
        summary="15 cartons repeat order booked and fulfilled.",
        order_qty="15 cartons",
        order_status="confirmed",
        order_due_offset=-1,
        action_title="Confirm delivery receipt from Gupta Kirana Mart",
        action_due_offset=-1,
        action_status="completed",
        action_priority="low",
    )
    add_demo_visit(
        customer_name="Kisan Wholesale Hub",
        exec_user=ravi,
        day_offset=-6,
        category="sales_visit",
        status="confirmed",
        transcript="Kisan Wholesale Hub ne 100 cartons bulk pricing pucha aur Rs 75000 payment aaj clear hoga bola.",
        purpose="Bulk wholesale pitch",
        summary="Discussed 100 cartons bulk deal; payment commitment due today.",
        order_qty="100 cartons",
        order_status="tentative",
        payment_amt="Rs. 75,000",
        payment_status="pending",
        payment_due_offset=0,
        action_title="Send bulk tier quotation to Kisan Wholesale Hub",
        action_due_offset=0,
        action_status="pending",
        action_priority="high",
        opportunity="100 cartons bulk monthly supply",
    )
    add_demo_visit(
        customer_name="Apex Cold Storage",
        exec_user=kabir,
        day_offset=-1,
        category="inspection",
        status="confirmed",
        transcript="Compressor outage inspected at Apex Cold Storage. Urgent claim review needed.",
        purpose="Insurance site inspection",
        summary="Documented compressor outage timeline for claim processing.",
        complaint="Temperature spike spoiled partial perishable stock",
        action_title="Upload compressor diagnostic report for Apex Cold Storage",
        action_due_offset=1,
        action_status="pending",
        action_priority="urgent",
    )
    # Intentionally leave ~11 customers unvisited >10 days (or never visited) so "unvisited customers" insights light up!
    add_demo_visit(
        customer_name="Shree Ganesh Retail",
        exec_user=kabir,
        day_offset=-18,
        category="sales_visit",
        status="confirmed",
        transcript="Old visit — Shree Ganesh Retail requested festive catalog next month.",
        purpose="Catalog check",
        summary="Festive catalog requested.",
        action_title="Share festive catalog PDF",
        action_due_offset=-15,
        action_status="completed",
        action_priority="low",
    )
    add_demo_visit(
        customer_name="City Neuro Clinic",
        exec_user=ananya,
        day_offset=-16,
        category="doctor_call",
        status="confirmed",
        transcript="Routine detailing call at City Neuro Clinic.",
        purpose="Doctor call",
        summary="Completed routine clinical check-in.",
        action_title="Drop updated literature next visit",
        action_due_offset=-10,
        action_status="completed",
        action_priority="low",
    )

    db.add(
        Notification(
            organization_id=org.id,
            user_id=manager.id,
            type="overdue_commitment",
            title="2 overdue payments require attention",
            message="Patel Supermart (Rs. 18,500) and Verma Provisions (Rs. 24,000) have overdue balances.",
            severity="urgent",
        )
    )
    db.add(
        AuditLog(
            organization_id=org.id,
            actor_user_id=admin.id,
            entity_type="organization",
            entity_id=str(org.id),
            action="demo_environment_initialized",
            summary="Initialized isolated Hackathon Demo sandbox (5 employees, 22 customers, realistic multi-week records).",
        )
    )
    db.commit()
    db.refresh(org)
    return org
