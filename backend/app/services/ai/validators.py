"""Resilient JSON extraction, schema sanitization, date hygiene, and report validation."""

import json
import re
from datetime import date
from typing import Any

from pydantic import ValidationError

from app.schemas.report import VisitReportSchema

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from raw LLM output, tolerating markdown code fences or surrounding prose."""
    text = (raw_text or "").strip()
    if not text:
        raise json.JSONDecodeError("Empty LLM response", text, 0)

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fence_match = _CODE_FENCE_RE.search(text)
    if fence_match:
        inner = fence_match.group(1).strip()
        try:
            parsed = json.loads(inner)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise json.JSONDecodeError("Could not locate JSON object in response", text, 0)


def _str_or_default(value: Any, default: str = "Not provided") -> str:
    if value is None:
        return default
    s = str(value).strip()
    return s if s else default


def _list_of_str(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        s = value.strip()
        return [s] if s and s.lower() != "not provided" else []
    if isinstance(value, list):
        out = []
        for item in value:
            if item is None:
                continue
            s = str(item).strip()
            if s:
                out.append(s)
        return out
    return []


def _clamp_enum(value: Any, allowed: set[str], fallback: str) -> str:
    s = str(value or "").strip().lower()
    return s if s in allowed else fallback


def sanitize_report_payload(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize non-strict compatible LLM outputs before strict Pydantic validation."""
    vi = raw_payload.get("visit_information") if isinstance(raw_payload.get("visit_information"), dict) else {}
    vs = raw_payload.get("visit_summary") if isinstance(raw_payload.get("visit_summary"), dict) else {}
    cr = raw_payload.get("customer_requirements") if isinstance(raw_payload.get("customer_requirements"), dict) else {}
    bo = raw_payload.get("business_opportunities") if isinstance(raw_payload.get("business_opportunities"), dict) else {}
    fu = raw_payload.get("follow_up") if isinstance(raw_payload.get("follow_up"), dict) else {}
    iw = raw_payload.get("important_warnings") if isinstance(raw_payload.get("important_warnings"), dict) else {}

    commitments_raw = raw_payload.get("commitments_made") if isinstance(raw_payload.get("commitments_made"), list) else []
    commitments = []
    for c in commitments_raw:
        if not isinstance(c, dict):
            continue
        desc = _str_or_default(c.get("description"), "")
        if not desc:
            continue
        commitments.append(
            {
                "owner_type": _clamp_enum(c.get("owner_type"), {"employee", "customer"}, "employee"),
                "commitment_type": _clamp_enum(
                    c.get("commitment_type"),
                    {"payment", "delivery", "order", "visit", "document", "service", "other"},
                    "other",
                ),
                "description": desc,
                "amount_or_quantity": _str_or_default(c.get("amount_or_quantity")),
                "due_date_iso": c.get("due_date_iso") if isinstance(c.get("due_date_iso"), str) and c.get("due_date_iso").strip().lower() not in {"", "null", "none", "not provided"} else None,
                "due_date_raw": _str_or_default(c.get("due_date_raw")),
                "confidence": _clamp_enum(c.get("confidence"), {"confirmed", "inferred"}, "confirmed"),
                "status": _clamp_enum(
                    c.get("status"),
                    {"pending", "fulfilled", "partial", "rescheduled", "cancelled"},
                    "pending",
                ),
            }
        )

    actions_raw = raw_payload.get("action_items") if isinstance(raw_payload.get("action_items"), list) else []
    actions = []
    for a in actions_raw:
        if not isinstance(a, dict):
            continue
        title = _str_or_default(a.get("title"), "")
        if not title:
            continue
        actions.append(
            {
                "title": title,
                "description": _str_or_default(a.get("description"), ""),
                "responsible_person": _str_or_default(a.get("responsible_person")),
                "responsible_role": _clamp_enum(
                    a.get("responsible_role"),
                    {"employee", "customer", "manager", "other"},
                    "employee",
                ),
                "due_date_iso": a.get("due_date_iso") if isinstance(a.get("due_date_iso"), str) and a.get("due_date_iso").strip().lower() not in {"", "null", "none", "not provided"} else None,
                "due_date_raw": _str_or_default(a.get("due_date_raw")),
                "priority": _clamp_enum(a.get("priority"), {"low", "medium", "high", "urgent"}, "medium"),
                "confidence": _clamp_enum(a.get("confidence"), {"confirmed", "inferred"}, "confirmed"),
                "dependencies": _str_or_default(a.get("dependencies"), ""),
            }
        )

    orders_raw = raw_payload.get("orders") if isinstance(raw_payload.get("orders"), list) else []
    orders = []
    for o in orders_raw:
        if not isinstance(o, dict):
            continue
        orders.append(
            {
                "product": _str_or_default(o.get("product")),
                "quantity": _str_or_default(o.get("quantity")),
                "estimated_value": _str_or_default(o.get("estimated_value")),
                "status": _clamp_enum(
                    o.get("status"),
                    {"confirmed", "tentative", "pending", "cancelled", "not_provided"},
                    "pending",
                ),
                "delivery_deadline_iso": o.get("delivery_deadline_iso") if isinstance(o.get("delivery_deadline_iso"), str) and o.get("delivery_deadline_iso").strip().lower() not in {"", "null", "none", "not provided"} else None,
                "delivery_deadline_raw": _str_or_default(o.get("delivery_deadline_raw")),
                "confidence": _clamp_enum(o.get("confidence"), {"confirmed", "inferred"}, "confirmed"),
            }
        )

    payments_raw = raw_payload.get("payment_details") if isinstance(raw_payload.get("payment_details"), list) else []
    payments = []
    for p in payments_raw:
        if not isinstance(p, dict):
            continue
        payments.append(
            {
                "amount": _str_or_default(p.get("amount")),
                "status": _clamp_enum(
                    p.get("status"),
                    {"pending", "promised", "received", "overdue", "not_provided"},
                    "pending",
                ),
                "expected_date_iso": p.get("expected_date_iso") if isinstance(p.get("expected_date_iso"), str) and p.get("expected_date_iso").strip().lower() not in {"", "null", "none", "not provided"} else None,
                "expected_date_raw": _str_or_default(p.get("expected_date_raw")),
                "notes": _str_or_default(p.get("notes")),
                "confidence": _clamp_enum(p.get("confidence"), {"confirmed", "inferred"}, "confirmed"),
            }
        )

    uncertain_raw = raw_payload.get("uncertain_or_unclear_items") if isinstance(raw_payload.get("uncertain_or_unclear_items"), list) else []
    uncertain = []
    for u in uncertain_raw:
        if not isinstance(u, dict):
            continue
        q = _str_or_default(u.get("clarification_question"), "")
        if not q:
            continue
        uncertain.append(
            {
                "phrase": _str_or_default(u.get("phrase"), "Unstated detail"),
                "reason": _str_or_default(u.get("reason"), "Needs confirmation"),
                "clarification_question": q,
            }
        )

    return {
        "schema_version": "2.0",
        "visit_information": {
            "employee_name": _str_or_default(vi.get("employee_name")),
            "customer_name": _str_or_default(vi.get("customer_name")),
            "customer_type_hint": _str_or_default(vi.get("customer_type_hint")),
            "visit_date": _str_or_default(vi.get("visit_date")),
            "visit_time": _str_or_default(vi.get("visit_time")),
            "location": _str_or_default(vi.get("location")),
            "visit_category": _str_or_default(vi.get("visit_category"), "sales_visit"),
            "visit_purpose": _str_or_default(vi.get("visit_purpose")),
        },
        "visit_summary": {
            "summary": _str_or_default(vs.get("summary")),
            "main_discussion_points": _list_of_str(vs.get("main_discussion_points")),
            "customer_feedback": _str_or_default(vs.get("customer_feedback")),
            "business_observations": _list_of_str(vs.get("business_observations")),
        },
        "customer_requirements": {
            "products_or_services_requested": _list_of_str(cr.get("products_or_services_requested")),
            "issues_or_complaints": _list_of_str(cr.get("issues_or_complaints")),
            "special_requirements": _list_of_str(cr.get("special_requirements")),
        },
        "orders": orders,
        "payment_details": payments,
        "commitments_made": commitments,
        "business_opportunities": {
            "potential_orders": _list_of_str(bo.get("potential_orders")),
            "sales_opportunities": _list_of_str(bo.get("sales_opportunities")),
            "upselling_or_cross_selling": _list_of_str(bo.get("upselling_or_cross_selling")),
        },
        "action_items": actions,
        "follow_up": {
            "next_follow_up_date_iso": fu.get("next_follow_up_date_iso") if isinstance(fu.get("next_follow_up_date_iso"), str) and fu.get("next_follow_up_date_iso").strip().lower() not in {"", "null", "none", "not provided"} else None,
            "next_follow_up_date_raw": _str_or_default(fu.get("next_follow_up_date_raw")),
            "purpose": _str_or_default(fu.get("purpose")),
            "suggested_channel": _clamp_enum(fu.get("suggested_channel"), {"whatsapp", "sms", "email"}, "whatsapp"),
        },
        "important_warnings": {
            "pending_payments": _list_of_str(iw.get("pending_payments")),
            "missed_commitments": _list_of_str(iw.get("missed_commitments")),
            "unresolved_complaints": _list_of_str(iw.get("unresolved_complaints")),
            "urgent_matters": _list_of_str(iw.get("urgent_matters")),
        },
        "detected_languages": _list_of_str(raw_payload.get("detected_languages")),
        "uncertain_or_unclear_items": uncertain,
        "missing_fields": _list_of_str(raw_payload.get("missing_fields")),
        "source_fact_grounding": _list_of_str(raw_payload.get("source_fact_grounding")),
        "evidence_quotes": [
            {
                "field": _str_or_default(eq.get("field"), "general"),
                "quote": _str_or_default(eq.get("quote"), ""),
                "support_type": _clamp_enum(
                    eq.get("support_type"), {"explicit", "inferred", "uncertain"}, "explicit"
                ),
            }
            for eq in (raw_payload.get("evidence_quotes") or [])
            if isinstance(eq, dict) and _str_or_default(eq.get("quote"), "")
        ],
        "industry_details": _sanitize_industry_details(raw_payload.get("industry_details")),
    }


def _sanitize_industry_details(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    fmcg = raw.get("fmcg") if isinstance(raw.get("fmcg"), dict) else None
    pharma = raw.get("pharma") if isinstance(raw.get("pharma"), dict) else None
    ins = raw.get("insurance") if isinstance(raw.get("insurance"), dict) else None
    if not any([fmcg, pharma, ins]):
        return None
    out: dict[str, Any] = {}
    if fmcg:
        out["fmcg"] = {
            "stock_availability": _str_or_default(fmcg.get("stock_availability")),
            "collections_received": _str_or_default(fmcg.get("collections_received")),
            "damaged_or_returned": _list_of_str(fmcg.get("damaged_or_returned")),
            "competitor_activity": _list_of_str(fmcg.get("competitor_activity")),
            "shelf_visibility": _str_or_default(fmcg.get("shelf_visibility")),
            "promotional_requirements": _list_of_str(fmcg.get("promotional_requirements")),
        }
    if pharma:
        out["pharma"] = {
            "facility_or_doctor": _str_or_default(pharma.get("facility_or_doctor")),
            "products_discussed": _list_of_str(pharma.get("products_discussed")),
            "samples_discussed_or_provided": _list_of_str(pharma.get("samples_discussed_or_provided")),
            "product_availability": _str_or_default(pharma.get("product_availability")),
            "stock_requirements": _list_of_str(pharma.get("stock_requirements")),
            "product_feedback": _str_or_default(pharma.get("product_feedback")),
            "business_inquiries": _list_of_str(pharma.get("business_inquiries")),
            "requested_information": _list_of_str(pharma.get("requested_information")),
        }
    if ins:
        out["insurance"] = {
            "site_or_property": _str_or_default(ins.get("site_or_property")),
            "claim_or_policy_ref": _str_or_default(ins.get("claim_or_policy_ref")),
            "inspection_purpose": _str_or_default(ins.get("inspection_purpose")),
            "observed_damage": _list_of_str(ins.get("observed_damage")),
            "reported_incident": _str_or_default(ins.get("reported_incident")),
            "documents_received": _list_of_str(ins.get("documents_received")),
            "documents_pending": _list_of_str(ins.get("documents_pending")),
            "evidence_references": _list_of_str(ins.get("evidence_references")),
            "verification_requirements": _list_of_str(ins.get("verification_requirements")),
            "observation_basis": _clamp_enum(
                ins.get("observation_basis"),
                {"reported", "independently_verified", "mixed", "not_provided"},
                "not_provided",
            ),
        }
    return out or None


def parse_iso_date_safe(value: str | None) -> date | None:
    if not value or value.strip().lower() in {"not provided", "null", "none", ""}:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def validate_and_enrich_report(
    raw_payload: dict[str, Any],
    *,
    transcript_text: str,
) -> tuple[VisitReportSchema, list[str], list[dict[str, str]]]:
    """Sanitize and validate AI output strictly against VisitReportSchema."""
    sanitized = sanitize_report_payload(raw_payload)
    report = VisitReportSchema.model_validate(sanitized)
    warnings: list[str] = []

    for comm in report.commitments_made:
        if comm.due_date_iso and parse_iso_date_safe(comm.due_date_iso) is None:
            warnings.append(
                f"Removed unparseable commitment due date '{comm.due_date_iso}' for '{comm.description}'."
            )
            comm.due_date_iso = None
        if comm.due_date_iso is None and comm.due_date_raw == "Not provided":
            warnings.append(f"Missing deadline for commitment: '{comm.description}'.")

    for order in report.orders:
        if order.delivery_deadline_iso and parse_iso_date_safe(order.delivery_deadline_iso) is None:
            warnings.append(f"Removed unparseable order delivery date '{order.delivery_deadline_iso}'.")
            order.delivery_deadline_iso = None

    for pay in report.payment_details:
        if pay.expected_date_iso and parse_iso_date_safe(pay.expected_date_iso) is None:
            warnings.append(f"Removed unparseable payment date '{pay.expected_date_iso}'.")
            pay.expected_date_iso = None

    for act in report.action_items:
        if act.due_date_iso and parse_iso_date_safe(act.due_date_iso) is None:
            warnings.append(
                f"Removed unparseable action item due date '{act.due_date_iso}' for '{act.title}'."
            )
            act.due_date_iso = None

    if report.follow_up.next_follow_up_date_iso and (
        parse_iso_date_safe(report.follow_up.next_follow_up_date_iso) is None
    ):
        warnings.append(
            f"Removed unparseable follow-up date '{report.follow_up.next_follow_up_date_iso}'."
        )
        report.follow_up.next_follow_up_date_iso = None

    if report.visit_information.customer_name == "Not provided":
        warnings.append("Customer/shop name was not detected — please select or enter it.")

    words = [w for w in transcript_text.split() if w.strip()]
    if len(words) < 6:
        warnings.append(
            "Transcript is very short; please review carefully for missing or unclear details."
        )

    lower_t = transcript_text.lower()
    unmatched_quotes = [
        q for q in report.source_fact_grounding if len(q) >= 8 and q.lower() not in lower_t
    ]
    if unmatched_quotes:
        warnings.append(
            f"{len(unmatched_quotes)} grounding quote(s) did not match the transcript verbatim — double-check extracted details."
        )

    clarifications = [item.model_dump() for item in report.uncertain_or_unclear_items]
    return report, warnings, clarifications


def format_validation_error(exc: ValidationError) -> str:
    parts = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:6]]
    return "; ".join(parts)
