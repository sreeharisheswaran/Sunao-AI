"""Organization-scoped customer name normalization and fuzzy matching."""

import re
import uuid
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer
from app.schemas.customer import CustomerMatchCandidate, CustomerMatchResponse

_STOP_WORDS = {"store", "shop", "general", "mart", "clinic", "pharmacy", "the", "ji", "pvt", "ltd"}


def normalize_customer_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    return " ".join(cleaned.split())


def _token_overlap_score(a: str, b: str) -> float:
    ta = {t for t in a.split() if t and t not in _STOP_WORDS} or set(a.split())
    tb = {t for t in b.split() if t and t not in _STOP_WORDS} or set(b.split())
    if not ta or not tb:
        return 0.0
    intersection = len(ta & tb)
    union = len(ta | tb)
    return intersection / union if union else 0.0


def match_customers(
    db: Session,
    *,
    organization_id: uuid.UUID,
    query: str,
    limit: int = 5,
    min_score: float = 0.45,
) -> CustomerMatchResponse:
    norm_q = normalize_customer_name(query)
    if not norm_q:
        return CustomerMatchResponse(
            query=query, exact_match=False, candidates=[], suggest_create_new=True
        )

    customers = db.scalars(
        select(Customer).where(Customer.organization_id == organization_id)
    ).all()

    scored: list[CustomerMatchCandidate] = []
    exact_match = False

    for cust in customers:
        norm_c = cust.normalized_name or normalize_customer_name(cust.name)
        if norm_q == norm_c:
            exact_match = True
            scored.append(
                CustomerMatchCandidate(
                    customer_id=cust.id,
                    name=cust.name,
                    customer_type=cust.customer_type,
                    city=cust.city,
                    contact_person=cust.contact_person,
                    similarity_score=1.0,
                    match_reason="Exact name match",
                )
            )
            continue

        seq_ratio = SequenceMatcher(None, norm_q, norm_c).ratio()
        tok_ratio = _token_overlap_score(norm_q, norm_c)
        substring_bonus = 0.2 if (norm_q in norm_c or norm_c in norm_q) else 0.0
        combined = min(0.99, max(seq_ratio, tok_ratio * 0.95) + substring_bonus * 0.5)

        if combined >= min_score:
            reason = (
                "Strong partial match"
                if (norm_q in norm_c or norm_c in norm_q)
                else ("Similar business keywords" if tok_ratio >= 0.5 else "Similar spelling")
            )
            scored.append(
                CustomerMatchCandidate(
                    customer_id=cust.id,
                    name=cust.name,
                    customer_type=cust.customer_type,
                    city=cust.city,
                    contact_person=cust.contact_person,
                    similarity_score=round(combined, 3),
                    match_reason=reason,
                )
            )

    scored.sort(key=lambda c: c.similarity_score, reverse=True)
    top = scored[:limit]
    suggest_new = not exact_match and (not top or top[0].similarity_score < 0.85)

    return CustomerMatchResponse(
        query=query,
        exact_match=exact_match,
        candidates=top,
        suggest_create_new=suggest_new,
    )
