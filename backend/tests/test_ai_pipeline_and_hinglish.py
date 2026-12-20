"""Tests for the real OpenAIService wrapper, Hinglish extraction, schema validation & pipeline."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from openai import RateLimitError
from sqlalchemy.orm import Session

from app.core.exceptions import AINotConfiguredError, AIProcessingError
from app.db.models import Organization, User, VisitRecord, AudioRecording
from app.services.ai.openai_client import OpenAIService
from app.services.pipeline import process_audio_recording_sync
from tests.conftest import make_valid_wav_bytes


HINGLISH_SAMPLE = (
    "Aaj Sharma General Store visit kiya. Shopkeeper ne bola ki last order ka payment "
    "pending hai. Maine unko bataya ki payment kal tak clear ho jayega. Unhone 20 cartons "
    "ka next order confirm kiya hai, delivery Friday tak chahiye."
)


def _sample_valid_report_dict() -> dict:
    return {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": "Ravi Verma",
            "customer_name": "Sharma General Store",
            "customer_type_hint": "retail_shop",
            "visit_date": "2026-12-20",
            "visit_time": "Not provided",
            "location": "Not provided",
            "visit_category": "sales_visit",
            "visit_purpose": "Order booking & payment follow-up",
        },
        "visit_summary": {
            "summary": "Customer flagged pending payment from last order and confirmed 20 cartons for Friday delivery.",
            "main_discussion_points": ["Pending payment", "20 cartons order confirmed"],
            "customer_feedback": "Not provided",
            "business_observations": [],
        },
        "customer_requirements": {
            "products_or_services_requested": ["20 cartons"],
            "issues_or_complaints": ["Last order payment pending"],
            "special_requirements": ["Delivery by Friday"],
        },
        "orders": [
            {
                "product": "Not provided",
                "quantity": "20 cartons",
                "estimated_value": "Not provided",
                "status": "confirmed",
                "delivery_deadline_iso": "2026-12-25",
                "delivery_deadline_raw": "Friday tak",
                "confidence": "confirmed",
            }
        ],
        "payment_details": [
            {
                "amount": "Not provided",
                "status": "pending",
                "expected_date_iso": "2026-12-21",
                "expected_date_raw": "kal tak",
                "notes": "Last order payment pending",
                "confidence": "confirmed",
            }
        ],
        "commitments_made": [
            {
                "owner_type": "employee",
                "commitment_type": "payment",
                "description": "Clear pending payment from previous order.",
                "amount_or_quantity": "Not provided",
                "due_date_iso": "2026-12-21",
                "due_date_raw": "kal tak",
                "confidence": "confirmed",
            },
            {
                "owner_type": "customer",
                "commitment_type": "order",
                "description": "Confirmed next order of 20 cartons.",
                "amount_or_quantity": "20 cartons",
                "due_date_iso": "2026-12-25",
                "due_date_raw": "Friday tak",
                "confidence": "confirmed",
            },
        ],
        "business_opportunities": {
            "potential_orders": ["20 cartons order"],
            "sales_opportunities": [],
            "upselling_or_cross_selling": [],
        },
        "action_items": [
            {
                "title": "Follow up on pending payment clearance",
                "description": "Check payment status before dispatch.",
                "responsible_person": "Ravi Verma",
                "responsible_role": "employee",
                "due_date_iso": "2026-12-21",
                "due_date_raw": "kal tak",
                "priority": "urgent",
                "confidence": "confirmed",
            }
        ],
        "follow_up": {
            "next_follow_up_date_iso": "2026-12-21",
            "next_follow_up_date_raw": "kal",
            "purpose": "Confirm payment clearance and order SKUs.",
            "suggested_channel": "whatsapp",
        },
        "important_warnings": {
            "pending_payments": ["Last order payment pending"],
            "missed_commitments": [],
            "unresolved_complaints": [],
            "urgent_matters": [],
        },
        "detected_languages": ["Hinglish", "Hindi", "English"],
        "uncertain_or_unclear_items": [
            {
                "phrase": "last order ka payment pending",
                "reason": "Amount was not stated.",
                "clarification_question": "What is the exact pending amount?",
            }
        ],
        "missing_fields": ["payment_amount", "product_sku"],
        "source_fact_grounding": [
            "last order ka payment pending hai",
            "20 cartons ka next order confirm kiya hai",
        ],
    }


def _mock_openai_client(transcript_text: str, report_dict: dict, followup_dict: dict | None = None):
    client = MagicMock()
    client.audio.transcriptions.create.return_value = SimpleNamespace(
        text=transcript_text,
        language=None,
        segments=[{"start": 0.0, "end": 3.5, "text": transcript_text, "avg_logprob": -0.2, "no_speech_prob": 0.05}],
    )
    chat_outputs = [json.dumps(report_dict)]
    if followup_dict is not None:
        chat_outputs.append(json.dumps(followup_dict))
    client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=out))])
        for out in chat_outputs
    ]
    return client


def test_openai_service_raises_when_unconfigured():
    service = OpenAIService()
    with pytest.raises(AINotConfiguredError):
        service.extract_visit_report(
            transcript_text=HINGLISH_SAMPLE,
            employee_name="Ravi Verma",
            visit_date=date(2026, 12, 20),
        )


def test_end_to_end_hinglish_pipeline_with_mocked_openai(db_session: Session, tmp_audio_dir: Path):
    org = Organization(name="AI Test Org", slug="ai-test-org", industry="fmcg")
    db_session.add(org)
    db_session.flush()
    user = User(
        organization_id=org.id,
        email="ravi@test.com",
        full_name="Ravi Verma",
        password_hash="hashed",
        role="field_executive",
    )
    db_session.add(user)
    db_session.flush()
    visit = VisitRecord(
        organization_id=org.id,
        executive_id=user.id,
        visit_date=date(2026, 12, 20),
        visit_category="sales_visit",
        status="draft",
    )
    db_session.add(visit)
    db_session.flush()

    org_audio = tmp_audio_dir / str(org.id)
    org_audio.mkdir(parents=True, exist_ok=True)
    wav_path = org_audio / "note.wav"
    wav_path.write_bytes(make_valid_wav_bytes())

    rec = AudioRecording(
        organization_id=org.id,
        visit_id=visit.id,
        uploaded_by_id=user.id,
        original_filename="note.wav",
        stored_filename="note.wav",
        storage_path=str(wav_path),
        mime_type="audio/wav",
        file_size_bytes=wav_path.stat().st_size,
        sha256_hash="a" * 64,
        processing_status="uploaded",
    )
    db_session.add(rec)
    db_session.commit()

    fake_client = _mock_openai_client(HINGLISH_SAMPLE, _sample_valid_report_dict())
    service = OpenAIService(client=fake_client)

    updated = process_audio_recording_sync(
        db_session, visit_id=visit.id, recording_id=rec.id, ai_service=service
    )

    assert updated.status == "needs_review"
    assert len(updated.transcriptions) == 1
    assert updated.transcriptions[0].detected_language == "Hinglish"
    assert len(updated.reports) == 1
    rep = updated.reports[0]
    assert rep.structured_json["visit_information"]["customer_name"] == "Sharma General Store"
    assert len(rep.structured_json["commitments_made"]) == 2
    assert rep.structured_json["important_warnings"]["pending_payments"] == [
        "Last order payment pending"
    ]
    assert len(rep.clarification_questions_json) == 1
    # Ensure un-matched customer emits confirmation warning instead of silently creating customer
    assert any("Sharma General Store" in w for w in rep.extraction_warnings_json)


def test_schema_validation_retry_on_invalid_json():
    bad_first = "{invalid json"
    good_second = json.dumps(_sample_valid_report_dict())
    fake_client = MagicMock()
    fake_client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=bad_first))]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=good_second))]),
    ]
    service = OpenAIService(client=fake_client)
    result = service.extract_visit_report(
        transcript_text=HINGLISH_SAMPLE,
        employee_name="Ravi Verma",
        visit_date=date(2026, 12, 20),
    )
    assert result.report.visit_information.customer_name == "Sharma General Store"
    assert fake_client.chat.completions.create.call_count == 2


def test_empty_transcript_short_circuits_without_calling_llm():
    fake_client = MagicMock()
    service = OpenAIService(client=fake_client)
    result = service.extract_visit_report(
        transcript_text="   ",
        employee_name="Ravi Verma",
        visit_date=date(2026, 12, 20),
    )
    fake_client.chat.completions.create.assert_not_called()
    assert result.report.visit_summary.summary == "Not provided"
    assert result.clarifications


def test_followup_generation_and_rate_limit_error_handling():
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "subject": None,
                            "body": "Hello Sharma Ji, thank you for confirming the 20 cartons order.",
                            "safety_note": None,
                        }
                    )
                )
            )
        ]
    )
    service = OpenAIService(client=fake_client)
    draft = service.generate_follow_up(
        report_json=_sample_valid_report_dict(),
        customer_name="Sharma General Store",
        contact_person="Ramesh Sharma",
        executive_name="Ravi Verma",
        channel="whatsapp",
        language="english",
        tone="friendly",
    )
    assert draft.subject is None
    assert "20 cartons" in draft.body

    # Simulate rate limit failure cleanly mapped to AIProcessingError
    resp = MagicMock()
    resp.request = MagicMock()
    resp.status_code = 429
    resp.headers = {}
    fake_client.chat.completions.create.side_effect = RateLimitError(
        "rate limit", response=resp, body=None
    )
    with pytest.raises(AIProcessingError):
        service.generate_follow_up(
            report_json=_sample_valid_report_dict(),
            customer_name="Sharma General Store",
            contact_person=None,
            executive_name="Ravi Verma",
            channel="whatsapp",
            language="hinglish",
            tone="professional",
        )
