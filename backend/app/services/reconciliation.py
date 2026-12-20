"""Deterministic, idempotent Cross-Visit Intelligence & Record Reconciliation Engine.

Security & correctness guarantees:
- Strict organization_id + customer_id scoping (never crosses tenants or fuzzy-merges customers).
- Exact integer paise (Decimal -> int) arithmetic — zero float drift.
- Negation-, future-tense-, and partial-aware delivery/clearance detection.
- Server-side authoritative proposal recomputation: NEVER trusts client-provided balances,
  received amounts, due dates, or unverified entity/task IDs.
- True DB-enforced idempotency via `reconciliation_events` unique `(organization_id, idempotency_key)`
  with nested SAVEPOINT protection against concurrent double-applies.
- Does NOT commit internally — callers control atomic transaction boundaries.
"""

import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timezone import today_local
from app.db.models import AIReport, ActionItem, Commitment, Customer, ReconciliationEvent, VisitRecord
from app.services.ai.validators import parse_iso_date_safe
from app.services.audit import record_audit_log

_AMOUNT_RE = re.compile(
    r"(?:₹|\brs\.?\s*|\binr\s*)?(\d+(?:,\d{2,3})*(?:\.\d+)?)\s*(lakh|lac|crore|cr|k|thousand)?",
    re.IGNORECASE,
)

_DELIVERED_POS_RE = re.compile(
    r"\b(delivered|delivery\s+done|delivery\s+completed|dispatched|bhej\s+diya|deliver\s+kar\s+diya|pahunch\s+gaya|mil\s+gaya\s+stock)\b",
    re.IGNORECASE,
)
_DELIVERED_NEG_OR_FUTURE_RE = re.compile(
    r"\b(not\s+(?:yet\s+)?delivered|order\s+not\s+delivered|was\s+not\s+delivered|never\s+delivered|"
    r"hasn'?t\s+been\s+delivered|haven'?t\s+delivered|deliver\s+nahi\s+hua|nahi\s+deliver(?:ed)?|"
    r"nahi\s+pahuncha|nahi\s+bheja|not\s+dispatched|pending\s+delivery|delivery\s+pending|"
    r"will\s+deliver|to\s+be\s+delivered|deliver\s+karenge|deliver\s+hoga|delivery\s+tomorrow|"
    r"delivery\s+on|delivery\s+by|kal\s+deliver|friday\s+tak\s+deliver|monday\s+tak\s+deliver|"
    r"partial(?:ly)?\s+delivered|half\s+delivered)\b",
    re.IGNORECASE,
)

_CLEARED_POS_RE = re.compile(
    r"\b(cleared|settled|paid\s+in\s+full|full\s+payment\s+received|poora\s+payment\s+(?:mila|de\s+diya|aa\s+gaya)|"
    r"pura\s+payment\s+(?:mila|de\s+diya|aa\s+gaya)|balance\s+zero|remaining\s+(?:cleared|paid|settled)|"
    r"payment\s+clear\s+ho\s+gaya)\b",
    re.IGNORECASE,
)
_CLEARED_NEG_OR_FUTURE_RE = re.compile(
    r"\b(not\s+cleared|not\s+paid|not\s+received|not\s+settled|nahi\s+mila|nahi\s+diya|"
    r"clear\s+nahi\s+hua|payment\s+pending|still\s+pending|will\s+(?:pay|clear|settle)|"
    r"promise[sd]?\s+to\s+pay|clear\s+ho\s+jayega|de\s+dega|dega|kal\s+tak\s+clear|"
    r"monday\s+tak\s+clear|friday\s+tak\s+clear|partial\s+payment|remaining\s+pending)\b",
    re.IGNORECASE,
)

_QTY_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(cartons?|peti|dabba|bori|strips?|boxes?|dozen|units?)?",
    re.IGNORECASE,
)


def parse_inr_paise(text: str | None) -> int | None:
    """Deterministically parse Indian currency text into exact integer paise (1 INR = 100 paise)."""
    if not text:
        return None
    raw = str(text).strip()
    if not raw or raw.lower() in {"not provided", "none", "null", "n/a"}:
        return None
    m = _AMOUNT_RE.search(raw)
    if not m:
        return None
    try:
        base = Decimal(m.group(1).replace(",", ""))
    except InvalidOperation:
        return None
    unit = (m.group(2) or "").lower()
    if unit in {"lakh", "lac"}:
        base *= Decimal("100000")
    elif unit in {"crore", "cr"}:
        base *= Decimal("10000000")
    elif unit in {"k", "thousand"}:
        base *= Decimal("1000")
    if base < 0:
        return None
    paise = int((base * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return paise


def format_paise(paise: int) -> str:
    """Format integer paise cleanly into INR string (e.g. 300000 -> '₹3,000')."""
    rupees = Decimal(paise) / Decimal("100")
    if paise % 100 == 0:
        return f"₹{int(rupees):,}"
    return f"₹{rupees:,.2f}"


# Backward-compatible helpers kept for existing callers/tests
def parse_inr_amount(text: str | None) -> float | None:
    paise = parse_inr_paise(text)
    return float(Decimal(paise) / Decimal("100")) if paise is not None else None


def format_inr(amount: float) -> str:
    paise = int((Decimal(str(amount)) * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return format_paise(paise)


def is_affirmative_delivery(text: str) -> bool:
    """Return True ONLY if text affirmatively reports delivery without negation/future/partial cues."""
    if not text or not text.strip():
        return False
    # Split into short clauses so negation in the same sentence protects against false positives
    clauses = re.split(r"[.;\n]|,\s*|\bbut\b|\blekin\b", text)
    for clause in clauses:
        c = clause.strip()
        if not c:
            continue
        if _DELIVERED_NEG_OR_FUTURE_RE.search(c):
            continue
        if _DELIVERED_POS_RE.search(c):
            return True
    return False


def is_affirmative_clearance(text: str) -> bool:
    """Return True ONLY if text affirmatively reports full payment clearance (not negated/future/partial)."""
    if not text or not text.strip():
        return False
    clauses = re.split(r"[.;\n]|,\s*|\bbut\b|\blekin\b", text)
    for clause in clauses:
        c = clause.strip()
        if not c:
            continue
        if _CLEARED_NEG_OR_FUTURE_RE.search(c):
            continue
        if _CLEARED_POS_RE.search(c):
            return True
    return False


def _extract_qty_tuple(text: str | None) -> tuple[Decimal, str] | None:
    if not text:
        return None
    m = _QTY_RE.search(str(text))
    if not m:
        return None
    return Decimal(m.group(1)), (m.group(2) or "").lower().rstrip("s")


def _extract_order_ref_tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    stop = {"order", "confirmed", "carton", "cartons", "peti", "delivery", "deliver", "delivered", "next", "for", "the", "aaj", "kal", "tak"}
    return {
        tok
        for tok in re.findall(r"[a-z0-9#_-]{3,}", str(text).lower())
        if tok not in stop
    }


def make_reconciliation_key(source_visit_id: uuid.UUID, target_commitment_id: uuid.UUID, operation: str) -> str:
    return f"{source_visit_id}:{target_commitment_id}:{operation}"


def _find_related_task(
    tasks: list[ActionItem],
    comm: Commitment,
    keywords: list[str],
) -> ActionItem | None:
    """Prefer exact `source_commitment_id` link; fall back only to same-visit, same-customer task."""
    for t in tasks:
        if t.source_commitment_id == comm.id:
            return t
    for t in tasks:
        if t.visit_id != comm.visit_id or t.customer_id != comm.customer_id:
            continue
        title_low = f"{t.title} {t.description}".lower()
        if any(k in title_low for k in keywords):
            return t
    return None


def _is_task_authorized_for_commitment(task: ActionItem, comm: Commitment, org_id: uuid.UUID) -> bool:
    if task.organization_id != org_id or comm.organization_id != org_id:
        return False
    if task.customer_id != comm.customer_id:
        return False
    if task.source_commitment_id is not None:
        return task.source_commitment_id == comm.id
    return task.visit_id == comm.visit_id


def build_reconciliation_proposals(
    db: Session,
    *,
    visit: VisitRecord,
    customer_id: uuid.UUID | None = None,
    report_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare current visit report against prior open commitments/tasks for the same customer."""
    resolved_cid = customer_id or visit.customer_id
    if not resolved_cid:
        return {
            "customer_id": None,
            "customer_name": None,
            "open_commitments_checked": 0,
            "open_tasks_checked": 0,
            "proposals": [],
            "already_reconciled": [],
            "note": "Link a verified customer first to check prior open commitments and tasks.",
        }

    customer = db.get(Customer, resolved_cid)
    if not customer or customer.organization_id != visit.organization_id:
        return {
            "customer_id": None,
            "customer_name": None,
            "open_commitments_checked": 0,
            "open_tasks_checked": 0,
            "proposals": [],
            "already_reconciled": [],
            "note": "Customer not found in this organization.",
        }

    if report_dict is None:
        latest = db.scalars(
            select(AIReport)
            .where(AIReport.visit_id == visit.id)
            .order_by(AIReport.created_at.desc())
        ).first()
        report_dict = (latest.confirmed_json or latest.structured_json) if latest else {}

    existing_events = db.scalars(
        select(ReconciliationEvent).where(
            ReconciliationEvent.organization_id == visit.organization_id,
            ReconciliationEvent.source_visit_id == visit.id,
        )
    ).all()
    applied_keys = {ev.idempotency_key for ev in existing_events}
    applied_target_ids = {ev.target_commitment_id for ev in existing_events}
    already_reconciled = [
        {
            "id": str(ev.id),
            "target_commitment_id": str(ev.target_commitment_id),
            "operation": ev.operation,
            "previous_amount": format_paise(ev.previous_amount_paise) if ev.previous_amount_paise is not None else None,
            "delta_amount": format_paise(ev.delta_amount_paise) if ev.delta_amount_paise is not None else None,
            "new_amount": format_paise(ev.new_amount_paise) if ev.new_amount_paise is not None else None,
            "new_status": ev.new_status,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in existing_events
    ]

    open_comms = db.scalars(
        select(Commitment)
        .where(
            Commitment.organization_id == visit.organization_id,
            Commitment.customer_id == customer.id,
            Commitment.visit_id != visit.id,
            Commitment.status.in_(["pending", "overdue"]),
        )
        .order_by(Commitment.due_date.asc().nulls_last(), Commitment.created_at.asc())
    ).all()

    open_tasks = db.scalars(
        select(ActionItem)
        .where(
            ActionItem.organization_id == visit.organization_id,
            ActionItem.customer_id == customer.id,
            ActionItem.visit_id != visit.id,
            ActionItem.status.in_(["pending", "in_progress", "overdue"]),
        )
        .order_by(ActionItem.due_date.asc().nulls_last(), ActionItem.created_at.asc())
    ).all()

    proposals: list[dict[str, Any]] = []
    payments = report_dict.get("payment_details") or []
    orders = report_dict.get("orders") or []
    summary_text = ((report_dict.get("visit_summary") or {}).get("summary") or "")
    new_commitments = report_dict.get("commitments_made") or []

    open_payment_comms = [
        c for c in open_comms if c.commitment_type == "payment" and c.id not in applied_target_ids
    ]
    open_order_comms = [
        c for c in open_comms if c.commitment_type in {"order", "delivery"} and c.id not in applied_target_ids
    ]

    # 1. Payment reconciliation (exact paise math + negation guards)
    received_payments = [p for p in payments if isinstance(p, dict) and p.get("status") == "received"]
    upcoming_payments = [
        p for p in payments if isinstance(p, dict) and p.get("status") in {"pending", "promised", "overdue"}
    ]

    if received_payments and open_payment_comms:
        total_received_paise = sum(parse_inr_paise(p.get("amount")) or 0 for p in received_payments)
        next_due_iso = None
        next_remaining_paise: int | None = None
        for up in upcoming_payments:
            if up.get("expected_date_iso") and not next_due_iso:
                parsed_d = parse_iso_date_safe(str(up.get("expected_date_iso")))
                if parsed_d:
                    next_due_iso = parsed_d.isoformat()
            rem_p = parse_inr_paise(up.get("amount"))
            if rem_p is not None and next_remaining_paise is None:
                next_remaining_paise = rem_p

        if len(open_payment_comms) > 1:
            proposals.append(
                {
                    "id": f"ambig_pay_{visit.id}",
                    "operation": "flag_ambiguous",
                    "entity_type": "commitment",
                    "entity_id": str(open_payment_comms[0].id),
                    "related_task_id": None,
                    "idempotency_key": None,
                    "title": f"Multiple open payment commitments ({len(open_payment_comms)}) — manual review required",
                    "reason": (
                        f"Payment received ({format_paise(total_received_paise) if total_received_paise > 0 else 'amount unstated'}), "
                        "but multiple open payment commitments exist for this customer. Sunao will not auto-merge."
                    ),
                    "before": {
                        "open_count": len(open_payment_comms),
                        "commitments": [
                            {
                                "id": str(c.id),
                                "amount": c.amount_or_quantity,
                                "due_date": c.due_date.isoformat() if c.due_date else None,
                            }
                            for c in open_payment_comms
                        ],
                    },
                    "after": {},
                    "requires_manual_choice": True,
                }
            )
        else:
            target = open_payment_comms[0]
            existing_paise = parse_inr_paise(target.amount_or_quantity)
            rel_task = _find_related_task(
                open_tasks, target, ["payment", "collect", "clear", "due", "paisa", "balance"]
            )
            cleared_hint = is_affirmative_clearance(summary_text) or (
                next_remaining_paise is not None and next_remaining_paise == 0
            )
            if (cleared_hint and total_received_paise == 0) or (
                existing_paise is not None and total_received_paise >= existing_paise > 0
            ):
                op = "fulfill_commitment"
                idem_key = make_reconciliation_key(visit.id, target.id, op)
                if idem_key not in applied_keys:
                    proposals.append(
                        {
                            "id": f"fulfill_pay_{target.id}",
                            "operation": op,
                            "entity_type": "commitment",
                            "entity_id": str(target.id),
                            "related_task_id": str(rel_task.id) if rel_task else None,
                            "idempotency_key": idem_key,
                            "title": f"Mark payment commitment fulfilled ({target.amount_or_quantity or 'balance cleared'})",
                            "reason": (
                                f"Received {format_paise(total_received_paise)} against open balance "
                                f"{target.amount_or_quantity or 'Not provided'}."
                                if total_received_paise > 0
                                else "Report affirmatively indicates the previous payment commitment was cleared."
                            ),
                            "before": {
                                "status": target.status,
                                "amount_or_quantity": target.amount_or_quantity,
                                "amount_paise": existing_paise,
                                "due_date": target.due_date.isoformat() if target.due_date else None,
                            },
                            "after": {
                                "status": "completed",
                                "amount_or_quantity": "₹0 (cleared)",
                                "new_amount_paise": 0,
                                "delta_amount_paise": total_received_paise or existing_paise,
                                "received_amount": float(Decimal(total_received_paise) / Decimal("100")),
                                "complete_task": bool(rel_task),
                            },
                            "requires_manual_choice": False,
                        }
                    )
            elif existing_paise is not None and 0 < total_received_paise < existing_paise:
                remaining_paise = existing_paise - total_received_paise
                op = "partial_payment"
                idem_key = make_reconciliation_key(visit.id, target.id, op)
                if idem_key not in applied_keys:
                    if next_remaining_paise is not None and next_remaining_paise != remaining_paise:
                        reason = (
                            f"Paid {format_paise(total_received_paise)} of {format_paise(existing_paise)} "
                            f"(server-computed balance {format_paise(remaining_paise)}, note mentions {format_paise(next_remaining_paise)} — verify before confirming)."
                        )
                    else:
                        reason = (
                            f"Partial payment of {format_paise(total_received_paise)} received against "
                            f"{format_paise(existing_paise)}. Remaining balance: {format_paise(remaining_paise)}."
                        )
                    proposals.append(
                        {
                            "id": f"partial_pay_{target.id}",
                            "operation": op,
                            "entity_type": "commitment",
                            "entity_id": str(target.id),
                            "related_task_id": str(rel_task.id) if rel_task else None,
                            "idempotency_key": idem_key,
                            "title": f"Record partial payment ({format_paise(total_received_paise)}) — {format_paise(remaining_paise)} remaining",
                            "reason": reason,
                            "before": {
                                "status": target.status,
                                "amount_or_quantity": target.amount_or_quantity,
                                "amount_paise": existing_paise,
                                "due_date": target.due_date.isoformat() if target.due_date else None,
                            },
                            "after": {
                                "status": "pending",
                                "amount_or_quantity": format_paise(remaining_paise),
                                "new_amount_paise": remaining_paise,
                                "delta_amount_paise": total_received_paise,
                                "received_amount": float(Decimal(total_received_paise) / Decimal("100")),
                                "original_amount_paise": existing_paise,
                                "new_due_date": next_due_iso or (target.due_date.isoformat() if target.due_date else None),
                            },
                            "requires_manual_choice": False,
                        }
                    )
    elif upcoming_payments and len(open_payment_comms) == 1:
        target = open_payment_comms[0]
        new_due = None
        for p in upcoming_payments:
            if p.get("expected_date_iso"):
                parsed_d = parse_iso_date_safe(str(p.get("expected_date_iso")))
                if parsed_d:
                    new_due = parsed_d.isoformat()
                    break
        old_due = target.due_date.isoformat() if target.due_date else None
        op = "reschedule_deadline"
        idem_key = make_reconciliation_key(visit.id, target.id, op)
        if new_due and new_due != old_due and idem_key not in applied_keys:
            rel_task = _find_related_task(
                open_tasks, target, ["payment", "collect", "clear", "due", "paisa", "balance"]
            )
            proposals.append(
                {
                    "id": f"resched_pay_{target.id}",
                    "operation": op,
                    "entity_type": "commitment",
                    "entity_id": str(target.id),
                    "related_task_id": str(rel_task.id) if rel_task else None,
                    "idempotency_key": idem_key,
                    "title": f"Reschedule payment deadline to {new_due}",
                    "reason": f"Existing open payment ({target.amount_or_quantity or 'balance'}) had deadline {old_due or 'unset'}.",
                    "before": {"due_date": old_due, "amount_or_quantity": target.amount_or_quantity},
                    "after": {"new_due_date": new_due},
                    "requires_manual_choice": False,
                }
            )

    # 2. Order delivery reconciliation (negation-safe + product/quantity check)
    delivery_texts = [summary_text] + [
        str(c.get("description") or "") for c in new_commitments if isinstance(c, dict)
    ]
    delivered_signal = any(is_affirmative_delivery(txt) for txt in delivery_texts)
    if delivered_signal and open_order_comms:
        evidence_blob = " ".join(
            [summary_text]
            + [f"{o.get('product', '')} {o.get('quantity', '')}" for o in orders if isinstance(o, dict)]
        )
        ev_qty = _extract_qty_tuple(evidence_blob)
        ev_tokens = _extract_order_ref_tokens(evidence_blob)

        if len(open_order_comms) > 1:
            proposals.append(
                {
                    "id": f"ambig_ord_{visit.id}",
                    "operation": "flag_ambiguous",
                    "entity_type": "commitment",
                    "entity_id": str(open_order_comms[0].id),
                    "related_task_id": None,
                    "idempotency_key": None,
                    "title": f"Multiple open order/delivery commitments ({len(open_order_comms)}) — review match",
                    "reason": "Delivery reported, but multiple open orders exist for this customer.",
                    "before": {"open_count": len(open_order_comms)},
                    "after": {},
                    "requires_manual_choice": True,
                }
            )
        else:
            target = open_order_comms[0]
            target_qty = _extract_qty_tuple(target.amount_or_quantity or target.description)
            target_tokens = _extract_order_ref_tokens(target.description)
            qty_mismatch = (
                ev_qty is not None
                and target_qty is not None
                and (ev_qty[0] != target_qty[0] or (ev_qty[1] and target_qty[1] and ev_qty[1] != target_qty[1]))
            )
            product_conflict = (
                bool(ev_tokens)
                and bool(target_tokens)
                and len(ev_tokens & target_tokens) == 0
                and len(orders) > 0
            )
            if qty_mismatch or product_conflict:
                proposals.append(
                    {
                        "id": f"ambig_ord_mismatch_{target.id}",
                        "operation": "flag_ambiguous",
                        "entity_type": "commitment",
                        "entity_id": str(target.id),
                        "related_task_id": None,
                        "idempotency_key": None,
                        "title": f"Order delivery detail mismatch — verify manually ({target.amount_or_quantity or target.description[:40]})",
                        "reason": (
                            "Delivered quantity or product reference does not cleanly match the open order commitment. "
                            "Resolve manually instead of auto-fulfilling."
                        ),
                        "before": {
                            "open_order": target.description,
                            "open_quantity": target.amount_or_quantity,
                        },
                        "after": {},
                        "requires_manual_choice": True,
                    }
                )
            else:
                op = "fulfill_commitment"
                idem_key = make_reconciliation_key(visit.id, target.id, op)
                if idem_key not in applied_keys:
                    rel_task = _find_related_task(
                        open_tasks, target, ["deliver", "dispatch", "order", "carton", "peti", "supply"]
                    )
                    proposals.append(
                        {
                            "id": f"fulfill_ord_{target.id}",
                            "operation": op,
                            "entity_type": "commitment",
                            "entity_id": str(target.id),
                            "related_task_id": str(rel_task.id) if rel_task else None,
                            "idempotency_key": idem_key,
                            "title": f"Mark order delivered/fulfilled ({target.amount_or_quantity or target.description[:40]})",
                            "reason": "Current visit affirmatively reports delivery matching the open order commitment.",
                            "before": {
                                "status": target.status,
                                "amount_or_quantity": target.amount_or_quantity,
                            },
                            "after": {
                                "status": "completed",
                                "complete_task": bool(rel_task),
                            },
                            "requires_manual_choice": False,
                        }
                    )

    # 3. Cancelled commitment signals
    for comm in new_commitments:
        if isinstance(comm, dict) and comm.get("status") == "cancelled":
            ctype = comm.get("commitment_type")
            candidates = [
                c for c in open_comms if c.commitment_type == ctype and c.id not in applied_target_ids
            ]
            if len(candidates) == 1:
                target = candidates[0]
                op = "cancel_commitment"
                idem_key = make_reconciliation_key(visit.id, target.id, op)
                if idem_key not in applied_keys:
                    proposals.append(
                        {
                            "id": f"cancel_{target.id}",
                            "operation": op,
                            "entity_type": "commitment",
                            "entity_id": str(target.id),
                            "related_task_id": None,
                            "idempotency_key": idem_key,
                            "title": f"Cancel prior {ctype} commitment: {target.description[:50]}",
                            "reason": "Current visit report marks this commitment as cancelled.",
                            "before": {"status": target.status},
                            "after": {"status": "cancelled"},
                            "requires_manual_choice": False,
                        }
                    )

    return {
        "customer_id": str(customer.id),
        "customer_name": customer.name,
        "open_commitments_checked": len(open_comms),
        "open_tasks_checked": len(open_tasks),
        "proposals": proposals,
        "already_reconciled": already_reconciled,
        "note": None,
    }


def apply_reconciliation_decisions(
    db: Session,
    *,
    visit: VisitRecord,
    actor_user_id: uuid.UUID,
    decisions: list[dict[str, Any]],
    customer_id: uuid.UUID | None = None,
    report_dict: dict[str, Any] | None = None,
    auto_commit: bool = False,
) -> dict[str, Any]:
    """Validate and apply ONLY server-verified, idempotent reconciliation decisions.

    - Recomputes authoritative proposals server-side (ignores client-supplied balances/amounts).
    - Rejects decisions with manipulated balances, wrong org/customer, or mismatched task IDs.
    - Persists `reconciliation_events` inside a nested SAVEPOINT for concurrency-safe idempotency.
    - Does NOT commit by default so callers can combine report confirmation + reconciliation atomically.
    """
    authoritative = build_reconciliation_proposals(
        db,
        visit=visit,
        customer_id=customer_id,
        report_dict=report_dict,
    )
    valid_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for prop in authoritative["proposals"]:
        if not prop.get("requires_manual_choice"):
            valid_by_key[(str(prop["entity_id"]), str(prop["operation"]))] = prop

    applied: list[dict[str, Any]] = []
    idempotent_skipped: list[str] = []
    rejected: list[dict[str, Any]] = []
    reconciled_types: set[str] = set()
    reconciled_obligations: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for d in decisions:
        op = str(d.get("operation") or "")
        entity_id_raw = str(d.get("entity_id") or "")
        if op in {"leave_unchanged", "flag_ambiguous", ""} or not entity_id_raw:
            rejected.append({"entity_id": entity_id_raw, "reason": "Operation not applicable or missing target."})
            continue

        try:
            cid = uuid.UUID(entity_id_raw)
        except ValueError:
            rejected.append({"entity_id": entity_id_raw, "reason": "Invalid target commitment ID."})
            continue

        # Already recorded? Idempotent no-op!
        idem_key = make_reconciliation_key(visit.id, cid, op)
        existing_ev = db.scalar(
            select(ReconciliationEvent).where(
                ReconciliationEvent.organization_id == visit.organization_id,
                ReconciliationEvent.idempotency_key == idem_key,
            )
        )
        if existing_ev:
            idempotent_skipped.append(idem_key)
            comm_existing = db.get(Commitment, cid)
            if comm_existing:
                reconciled_types.add(comm_existing.commitment_type)
            continue

        # Verify against DB ownership BEFORE anything else — use row-level lock on PostgreSQL
        comm = db.scalars(
            select(Commitment).where(Commitment.id == cid).with_for_update()
        ).first()
        resolved_cust_id = customer_id or visit.customer_id
        if not comm or comm.organization_id != visit.organization_id:
            rejected.append({"entity_id": entity_id_raw, "reason": "Target commitment not found in organization."})
            continue
        if not resolved_cust_id or comm.customer_id != resolved_cust_id:
            rejected.append({"entity_id": entity_id_raw, "reason": "Target commitment does not belong to this customer."})
            continue

        # Optimistic concurrency control: reject stale proposals if another visit modified this commitment
        live_paise = parse_inr_paise(comm.amount_or_quantity)
        exp_status = d.get("expected_status")
        exp_paise = d.get("expected_amount_paise")
        if exp_status is not None and str(exp_status) != comm.status:
            rejected.append(
                {
                    "entity_id": entity_id_raw,
                    "stale": True,
                    "reason": (
                        f"Stale proposal: commitment status changed from '{exp_status}' to '{comm.status}'. "
                        "Refresh proposals before confirming."
                    ),
                }
            )
            continue
        if exp_paise is not None and live_paise is not None and int(exp_paise) != live_paise:
            rejected.append(
                {
                    "entity_id": entity_id_raw,
                    "stale": True,
                    "reason": (
                        f"Stale proposal: commitment balance changed from {format_paise(int(exp_paise))} "
                        f"to {format_paise(live_paise)}. Refresh proposals before confirming."
                    ),
                }
            )
            continue

        # Verify decision corresponds to a valid server-derived proposal
        prop = valid_by_key.get((str(cid), op))
        if not prop:
            rejected.append(
                {
                    "entity_id": entity_id_raw,
                    "reason": "Stale or unsupported reconciliation proposal (does not match current report evidence).",
                }
            )
            continue

        # Reject tampered client-supplied amounts/balances if provided
        after_spec = prop["after"]
        if d.get("new_amount_or_quantity") is not None:
            client_paise = parse_inr_paise(str(d.get("new_amount_or_quantity")))
            server_paise = after_spec.get("new_amount_paise")
            if server_paise is not None and client_paise != server_paise:
                rejected.append(
                    {
                        "entity_id": entity_id_raw,
                        "reason": (
                            f"Client-submitted balance ({d.get('new_amount_or_quantity')}) does not match "
                            f"server-verified balance ({after_spec.get('amount_or_quantity')})."
                        ),
                    }
                )
                continue
        if d.get("received_amount") is not None:
            client_rec_paise = parse_inr_paise(str(d.get("received_amount")))
            server_rec_paise = after_spec.get("delta_amount_paise")
            if server_rec_paise is not None and client_rec_paise != server_rec_paise:
                rejected.append(
                    {
                        "entity_id": entity_id_raw,
                        "reason": "Client-submitted received amount does not match report evidence.",
                    }
                )
                continue

        # Validate related task strictly if supplied (or use server-derived task)
        task: ActionItem | None = None
        rel_task_id_raw = d.get("related_task_id") or prop.get("related_task_id")
        if rel_task_id_raw:
            try:
                task_uuid = uuid.UUID(str(rel_task_id_raw))
            except ValueError:
                rejected.append({"entity_id": entity_id_raw, "reason": "Invalid related action item ID."})
                continue
            cand_task = db.get(ActionItem, task_uuid)
            if not cand_task or not _is_task_authorized_for_commitment(cand_task, comm, visit.organization_id):
                rejected.append(
                    {
                        "entity_id": entity_id_raw,
                        "reason": "Related action item does not belong to this customer and commitment.",
                    }
                )
                continue
            task = cand_task

        before_status = comm.status
        prev_paise = parse_inr_paise(comm.amount_or_quantity)
        delta_paise = after_spec.get("delta_amount_paise")
        new_paise = after_spec.get("new_amount_paise")
        before_snapshot = {
            "status": comm.status,
            "amount_or_quantity": comm.amount_or_quantity,
            "due_date": comm.due_date.isoformat() if comm.due_date else None,
            "description": comm.description,
        }

        try:
            with db.begin_nested():
                ev = ReconciliationEvent(
                    organization_id=visit.organization_id,
                    source_visit_id=visit.id,
                    target_commitment_id=comm.id,
                    related_action_item_id=task.id if task else None,
                    operation=op,
                    idempotency_key=idem_key,
                    previous_amount_paise=prev_paise,
                    delta_amount_paise=delta_paise,
                    new_amount_paise=new_paise,
                    previous_status=before_status,
                    new_status=str(after_spec.get("status") or before_status),
                    actor_user_id=actor_user_id,
                )
                db.add(ev)
                db.flush()

                if op == "fulfill_commitment":
                    comm.status = "completed"
                    comm.resolved_at = now
                    if after_spec.get("amount_or_quantity"):
                        comm.amount_or_quantity = str(after_spec["amount_or_quantity"])[:120]
                    if task and task.status != "completed":
                        task_before = {"status": task.status}
                        task.status = "completed"
                        task.completed_at = now
                        record_audit_log(
                            db,
                            organization_id=visit.organization_id,
                            actor_user_id=actor_user_id,
                            entity_type="action_item",
                            entity_id=task.id,
                            action="reconciled_task_completed",
                            summary=f"Completed task '{task.title}' via confirmed visit reconciliation.",
                            before_json=task_before,
                            after_json={"status": "completed", "reconciled_by_visit_id": str(visit.id)},
                        )

                elif op == "partial_payment":
                    server_balance_label = str(after_spec["amount_or_quantity"])
                    orig_label = comm.amount_or_quantity or "original"
                    comm.amount_or_quantity = server_balance_label[:120]
                    note_suffix = (
                        f" [Reconciled on {today_local().isoformat()} via {str(visit.id)[:8]}: "
                        f"received {format_paise(int(delta_paise or 0))} of {orig_label}]"
                    )
                    if note_suffix not in comm.description:
                        comm.description = f"{comm.description}{note_suffix}"
                    new_due_str = after_spec.get("new_due_date")
                    if new_due_str:
                        parsed = parse_iso_date_safe(str(new_due_str))
                        if parsed:
                            comm.due_date = parsed
                            comm.status = "pending"
                            if task and task.status != "completed":
                                task.due_date = parsed
                                task.status = "pending"

                elif op == "reschedule_deadline":
                    parsed = parse_iso_date_safe(str(after_spec.get("new_due_date") or ""))
                    if parsed:
                        comm.due_date = parsed
                        comm.status = "pending"
                        if task and task.status != "completed":
                            task.due_date = parsed
                            task.status = "pending"

                elif op == "cancel_commitment":
                    comm.status = "cancelled"
                    comm.resolved_at = now

                after_snapshot = {
                    "status": comm.status,
                    "amount_or_quantity": comm.amount_or_quantity,
                    "due_date": comm.due_date.isoformat() if comm.due_date else None,
                    "reconciled_by_visit_id": str(visit.id),
                    "idempotency_key": idem_key,
                }
                ev.new_status = comm.status
                record_audit_log(
                    db,
                    organization_id=visit.organization_id,
                    actor_user_id=actor_user_id,
                    entity_type="commitment",
                    entity_id=comm.id,
                    action=f"reconciled_{op}",
                    summary=f"Reconciled commitment via visit {visit.id} ({op}).",
                    before_json=before_snapshot,
                    after_json=after_snapshot,
                )
                reconciled_types.add(comm.commitment_type)
                reconciled_obligations.append(
                    {
                        "commitment_type": comm.commitment_type,
                        "previous_amount_paise": prev_paise,
                        "delta_amount_paise": delta_paise,
                        "new_amount_paise": new_paise,
                        "previous_amount_label": before_snapshot.get("amount_or_quantity"),
                        "description": before_snapshot.get("description") or "",
                        "operation": op,
                    }
                )
                applied.append(
                    {
                        "entity_id": str(comm.id),
                        "operation": op,
                        "idempotency_key": idem_key,
                        "after": after_snapshot,
                    }
                )
        except IntegrityError:
            # Concurrent request already persisted this exact idempotency_key
            idempotent_skipped.append(idem_key)

    if auto_commit:
        db.commit()

    return {
        "applied_count": len(applied),
        "applied": applied,
        "idempotent_skipped": idempotent_skipped,
        "rejected": rejected,
        "reconciled_commitment_types": sorted(reconciled_types),
        "reconciled_obligations": reconciled_obligations,
    }
