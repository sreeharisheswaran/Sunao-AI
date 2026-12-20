"""AI Report Quality Checker: deterministic scoring, gap detection & clarification questions."""

import re
from typing import Any

from app.schemas.report import VisitReportSchema

_VAGUE_DATE_TERMS = {"soon", "jaldi", "shortly", "later", "baad mein", "asap", "tbd", "sometime"}
_GENERIC_VALUES = {"", "not provided", "n/a", "none", "unknown", "null"}


def _is_missing(value: str | None) -> bool:
    return (value or "").strip().lower() in _GENERIC_VALUES


def _is_vague_date(raw: str | None) -> bool:
    if _is_missing(raw):
        return False
    low = (raw or "").strip().lower()
    return any(term in low for term in _VAGUE_DATE_TERMS)


def evaluate_report_quality(
    report: VisitReportSchema,
    *,
    clarification_answers: dict[str, str] | None = None,
    has_linked_customer: bool = False,
) -> dict[str, Any]:
    """Inspect a structured visit report before finalization.

    Returns:
      - score: int (0–100)
      - status: "ready" | "needs_clarification" | "incomplete"
      - checks: list of {key, label, passed, severity, message}
      - missing_items: list[str]
      - clarification_questions: list of {id, field, phrase, reason, question, severity, answered}
    """
    answers = clarification_answers or {}
    checks: list[dict[str, Any]] = []
    missing_items: list[str] = []
    questions: list[dict[str, Any]] = []
    deductions = 0

    def add_question(qid: str, field: str, phrase: str, reason: str, question: str, severity: str = "warning"):
        ans = (answers.get(qid) or "").strip()
        questions.append(
            {
                "id": qid,
                "field": field,
                "phrase": phrase,
                "reason": reason,
                "question": question,
                "severity": severity,
                "answered": bool(ans),
                "answer": ans,
            }
        )

    # 1. Customer details
    customer_ok = has_linked_customer or not _is_missing(report.visit_information.customer_name)
    checks.append(
        {
            "key": "customer",
            "label": "Customer identified",
            "passed": customer_ok,
            "severity": "critical",
            "message": "Customer/shop is clearly identified." if customer_ok else "Customer or shop name is missing.",
        }
    )
    if not customer_ok:
        deductions += 25
        missing_items.append("Customer / shop name")
        add_question(
            "missing_customer",
            "visit_information.customer_name",
            "Not mentioned",
            "Required to update customer visit history and commitments.",
            "Which customer, shop, clinic, or site did you visit?",
            "critical",
        )

    # 2. Visit summary & purpose
    summary_ok = not _is_missing(report.visit_summary.summary) and len(report.visit_summary.summary.strip()) >= 12
    checks.append(
        {
            "key": "summary",
            "label": "Visit summary captured",
            "passed": summary_ok,
            "severity": "critical",
            "message": "Clear summary recorded." if summary_ok else "Visit summary is missing or too brief.",
        }
    )
    if not summary_ok:
        deductions += 20
        missing_items.append("Visit summary")
        add_question(
            "missing_summary",
            "visit_summary.summary",
            "Brief / empty summary",
            "Managers need a clear recap of what happened during the visit.",
            "What were the main discussion points and outcome of this visit?",
            "critical",
        )

    # 3. Order quantities & product check
    order_issue = False
    for idx, order in enumerate(report.orders):
        if _is_missing(order.quantity):
            order_issue = True
            deductions += 10
            missing_items.append(f"Order quantity ({order.product})")
            add_question(
                f"order_qty_{idx}",
                f"orders.{idx}.quantity",
                order.product,
                "Order was mentioned without a quantity.",
                f"What exact quantity was discussed for '{order.product}'?",
                "warning",
            )
        if _is_missing(order.delivery_deadline_raw) and not order.delivery_deadline_iso and order.status == "confirmed":
            order_issue = True
            deductions += 6
            add_question(
                f"order_due_{idx}",
                f"orders.{idx}.delivery_deadline_iso",
                f"{order.quantity} ({order.status})",
                "Confirmed order has no delivery deadline.",
                f"When should the confirmed order of '{order.quantity}' be delivered?",
                "info",
            )
    checks.append(
        {
            "key": "orders",
            "label": "Order details complete",
            "passed": not order_issue,
            "severity": "warning",
            "message": (
                "No order gaps detected."
                if not order_issue
                else "One or more orders are missing quantity or delivery deadline."
            ),
        }
    )

    # 4. Payment commitment clarity
    payment_issue = False
    for idx, pay in enumerate(report.payment_details):
        if pay.status in {"pending", "promised", "overdue"}:
            if not pay.expected_date_iso and (_is_missing(pay.expected_date_raw) or _is_vague_date(pay.expected_date_raw)):
                payment_issue = True
                deductions += 10
                missing_items.append("Expected payment date")
                add_question(
                    f"payment_date_{idx}",
                    f"payment_details.{idx}.expected_date_iso",
                    pay.expected_date_raw if not _is_missing(pay.expected_date_raw) else "Payment pending",
                    "Payment deadline is missing or too vague (e.g., 'soon').",
                    "Can you specify the exact expected payment date?",
                    "warning",
                )
            if _is_missing(pay.amount):
                payment_issue = True
                deductions += 6
                missing_items.append("Payment amount")
                add_question(
                    f"payment_amt_{idx}",
                    f"payment_details.{idx}.amount",
                    "Amount not stated",
                    "Pending payment amount was not mentioned.",
                    "What is the approximate or exact pending payment amount (if known)?",
                    "info",
                )
    # Also inspect free-text pending_payments warnings if payment_details was empty
    if not report.payment_details and report.important_warnings.pending_payments:
        warn_text = " ".join(report.important_warnings.pending_payments)
        if _is_vague_date(warn_text) or not re.search(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|kal|parso|tomorrow|today|week|\d{4}-\d{2}-\d{2})\b", warn_text.lower()):
            payment_issue = True
            deductions += 8
            add_question(
                "payment_warn_date",
                "important_warnings.pending_payments",
                report.important_warnings.pending_payments[0][:80],
                "Pending payment raised without a clear due date.",
                "When is the pending payment expected to be cleared?",
                "warning",
            )
    checks.append(
        {
            "key": "payments",
            "label": "Payment commitments clear",
            "passed": not payment_issue,
            "severity": "warning",
            "message": (
                "Payment expectations are clear or none mentioned."
                if not payment_issue
                else "Pending payment is missing an exact date or amount."
            ),
        }
    )

    # 5. Missing deadlines on commitments / action items
    deadline_missing = False
    for idx, comm in enumerate(report.commitments_made):
        if not comm.due_date_iso and (_is_missing(comm.due_date_raw) or _is_vague_date(comm.due_date_raw)):
            deadline_missing = True
            deductions += 6
            add_question(
                f"comm_due_{idx}",
                f"commitments_made.{idx}.due_date_iso",
                comm.description[:80],
                "Commitment has no specific target date.",
                f"What is the target deadline for: '{comm.description[:60]}'?",
                "info",
            )
    for idx, act in enumerate(report.action_items):
        if act.priority in {"urgent", "high"} and not act.due_date_iso and _is_missing(act.due_date_raw):
            deadline_missing = True
            deductions += 5
            add_question(
                f"act_due_{idx}",
                f"action_items.{idx}.due_date_iso",
                act.title[:80],
                "High-priority action item lacks a deadline.",
                f"When should '{act.title[:60]}' be completed?",
                "info",
            )
    checks.append(
        {
            "key": "deadlines",
            "label": "Commitments & task deadlines",
            "passed": not deadline_missing,
            "severity": "info",
            "message": (
                "All key commitments and high-priority actions have target dates."
                if not deadline_missing
                else "Some commitments or priority tasks need specific deadlines."
            ),
        }
    )

    # 6. Contradiction check (deterministic heuristics)
    contradictions: list[str] = []
    order_statuses = {o.status for o in report.orders}
    if "confirmed" in order_statuses and "cancelled" in order_statuses:
        contradictions.append("Report mentions both confirmed and cancelled orders — please verify which applies.")
    pay_statuses = {p.status for p in report.payment_details}
    if "received" in pay_statuses and ("pending" in pay_statuses or "overdue" in pay_statuses):
        contradictions.append("Report lists payments as both received and pending/overdue — confirm if these are separate invoices.")
    if contradictions:
        deductions += 10
        for idx, msg in enumerate(contradictions):
            add_question(
                f"contradiction_{idx}",
                "visit_summary.summary",
                "Possible contradiction",
                msg,
                f"Please clarify: {msg}",
                "warning",
            )
    checks.append(
        {
            "key": "consistency",
            "label": "No contradictory statements",
            "passed": not contradictions,
            "severity": "warning",
            "message": "No conflicting order or payment states detected." if not contradictions else contradictions[0],
        }
    )

    # 7. Follow-up completeness
    followup_needed = bool(report.action_items or report.commitments_made or report.important_warnings.pending_payments)
    followup_ok = (not followup_needed) or (
        not _is_missing(report.follow_up.purpose)
        and (bool(report.follow_up.next_follow_up_date_iso) or not _is_missing(report.follow_up.next_follow_up_date_raw))
    )
    checks.append(
        {
            "key": "follow_up",
            "label": "Follow-up plan defined",
            "passed": followup_ok,
            "severity": "info",
            "message": (
                "Follow-up date and purpose are set."
                if followup_ok
                else "Add a next follow-up date and purpose to close the loop."
            ),
        }
    )
    if not followup_ok:
        deductions += 6

    # 8. Include AI-detected ambiguous items (deduplicated against existing structured questions)
    existing_phrases = {q["phrase"].lower() for q in questions}
    existing_contexts = [
        f"{q['phrase']} {q['reason']} {q['question']}".lower() for q in questions
    ]
    for idx, item in enumerate(report.uncertain_or_unclear_items):
        if item.phrase.lower() in existing_phrases:
            continue
        ctx_low = f"{item.phrase} {item.reason} {item.clarification_question}".lower()
        # Avoid asking twice for the exact same missing payment amount / date
        if ("payment" in ctx_low and "amount" in ctx_low) and any(
            "payment" in eq and "amount" in eq for eq in existing_contexts
        ):
            continue
        if ("payment" in ctx_low and "date" in ctx_low) and any(
            "payment" in eq and "date" in eq for eq in existing_contexts
        ):
            continue
        add_question(
            f"ai_unclear_{idx}",
            "uncertain_or_unclear_items",
            item.phrase,
            item.reason,
            item.clarification_question,
            "info",
        )
        deductions += 3

    # Reward answered clarifications back!
    answered_bonus = sum(6 for q in questions if q["answered"])
    unanswered_critical = any(q["severity"] == "critical" and not q["answered"] for q in questions)
    unanswered_warnings = any(q["severity"] == "warning" and not q["answered"] for q in questions)

    score = max(0, min(100, 100 - deductions + answered_bonus))
    if unanswered_critical or score < 55:
        status = "incomplete"
    elif unanswered_warnings or score < 82:
        status = "needs_clarification"
    else:
        status = "ready"

    return {
        "score": score,
        "status": status,
        "checks": checks,
        "missing_items": sorted(set(missing_items)),
        "clarification_questions": questions,
        "unanswered_count": sum(1 for q in questions if not q["answered"]),
    }
