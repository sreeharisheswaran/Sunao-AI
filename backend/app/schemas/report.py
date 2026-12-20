"""Structured visit report schema (v2.0, backward-compatible with v1.0) with orders, payments & action plan."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConfidenceLevel = Literal["confirmed", "inferred"]
PriorityLevel = Literal["low", "medium", "high", "urgent"]
ChannelType = Literal["whatsapp", "sms", "email"]
CommitmentType = Literal["payment", "delivery", "order", "visit", "document", "service", "other"]
OwnerType = Literal["employee", "customer"]
ResponsibleRole = Literal["employee", "customer", "manager", "other"]
OrderStatus = Literal["confirmed", "tentative", "pending", "cancelled", "not_provided"]
PaymentStatus = Literal["pending", "promised", "received", "overdue", "not_provided"]


def _clean_or_not_provided(value: str | None) -> str:
    if value is None:
        return "Not provided"
    stripped = str(value).strip()
    return stripped if stripped else "Not provided"


class VisitInformation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_name: str = "Not provided"
    customer_name: str = "Not provided"
    customer_type_hint: str = "Not provided"
    visit_date: str = "Not provided"
    visit_time: str = "Not provided"
    location: str = "Not provided"
    visit_category: str = "sales_visit"
    visit_purpose: str = "Not provided"

    @field_validator(
        "employee_name",
        "customer_name",
        "customer_type_hint",
        "visit_date",
        "visit_time",
        "location",
        "visit_category",
        "visit_purpose",
        mode="before",
    )
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class VisitSummarySection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = "Not provided"
    main_discussion_points: list[str] = Field(default_factory=list)
    customer_feedback: str = "Not provided"
    business_observations: list[str] = Field(default_factory=list)

    @field_validator("summary", "customer_feedback", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class CustomerRequirementsSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    products_or_services_requested: list[str] = Field(default_factory=list)
    issues_or_complaints: list[str] = Field(default_factory=list)
    special_requirements: list[str] = Field(default_factory=list)


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product: str = "Not provided"
    quantity: str = "Not provided"
    estimated_value: str = "Not provided"
    status: OrderStatus = "pending"
    delivery_deadline_iso: str | None = None
    delivery_deadline_raw: str = "Not provided"
    confidence: ConfidenceLevel = "confirmed"

    @field_validator(
        "product",
        "quantity",
        "estimated_value",
        "delivery_deadline_raw",
        mode="before",
    )
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class PaymentDetailItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: str = "Not provided"
    status: PaymentStatus = "pending"
    expected_date_iso: str | None = None
    expected_date_raw: str = "Not provided"
    notes: str = "Not provided"
    confidence: ConfidenceLevel = "confirmed"

    @field_validator("amount", "expected_date_raw", "notes", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class CommitmentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner_type: OwnerType = "employee"
    commitment_type: CommitmentType = "other"
    description: str = Field(min_length=1)
    amount_or_quantity: str = "Not provided"
    due_date_iso: str | None = None
    due_date_raw: str = "Not provided"
    confidence: ConfidenceLevel = "confirmed"
    status: Literal["pending", "fulfilled", "partial", "rescheduled", "cancelled"] = "pending"

    @field_validator("amount_or_quantity", "due_date_raw", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class BusinessOpportunitiesSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    potential_orders: list[str] = Field(default_factory=list)
    sales_opportunities: list[str] = Field(default_factory=list)
    upselling_or_cross_selling: list[str] = Field(default_factory=list)


class ActionItemExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    description: str = ""
    responsible_person: str = "Not provided"
    responsible_role: ResponsibleRole = "employee"
    due_date_iso: str | None = None
    due_date_raw: str = "Not provided"
    priority: PriorityLevel = "medium"
    confidence: ConfidenceLevel = "confirmed"
    dependencies: str = ""

    @field_validator("responsible_person", "due_date_raw", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class EvidenceQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = "general"
    quote: str = Field(min_length=1)
    support_type: Literal["explicit", "inferred", "uncertain"] = "explicit"


class FMCGDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stock_availability: str = "Not provided"
    collections_received: str = "Not provided"
    damaged_or_returned: list[str] = Field(default_factory=list)
    competitor_activity: list[str] = Field(default_factory=list)
    shelf_visibility: str = "Not provided"
    promotional_requirements: list[str] = Field(default_factory=list)

    @field_validator("stock_availability", "collections_received", "shelf_visibility", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class PharmaDetails(BaseModel):
    """Business-only pharma rep details (no medical/prescription advice, no patient PII)."""

    model_config = ConfigDict(extra="forbid")

    facility_or_doctor: str = "Not provided"
    products_discussed: list[str] = Field(default_factory=list)
    samples_discussed_or_provided: list[str] = Field(default_factory=list)
    product_availability: str = "Not provided"
    stock_requirements: list[str] = Field(default_factory=list)
    product_feedback: str = "Not provided"
    business_inquiries: list[str] = Field(default_factory=list)
    requested_information: list[str] = Field(default_factory=list)

    @field_validator("facility_or_doctor", "product_availability", "product_feedback", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class InsuranceDetails(BaseModel):
    """Site inspection details distinguishing reported vs verified observations (never final claim decisions)."""

    model_config = ConfigDict(extra="forbid")

    site_or_property: str = "Not provided"
    claim_or_policy_ref: str = "Not provided"
    inspection_purpose: str = "Not provided"
    observed_damage: list[str] = Field(default_factory=list)
    reported_incident: str = "Not provided"
    documents_received: list[str] = Field(default_factory=list)
    documents_pending: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    verification_requirements: list[str] = Field(default_factory=list)
    observation_basis: Literal["reported", "independently_verified", "mixed", "not_provided"] = "not_provided"

    @field_validator(
        "site_or_property",
        "claim_or_policy_ref",
        "inspection_purpose",
        "reported_incident",
        mode="before",
    )
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class IndustryDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fmcg: FMCGDetails | None = None
    pharma: PharmaDetails | None = None
    insurance: InsuranceDetails | None = None


class FollowUpSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_follow_up_date_iso: str | None = None
    next_follow_up_date_raw: str = "Not provided"
    purpose: str = "Not provided"
    suggested_channel: ChannelType = "whatsapp"

    @field_validator("next_follow_up_date_raw", "purpose", mode="before")
    @classmethod
    def normalize_blank(cls, v: str | None) -> str:
        return _clean_or_not_provided(v)


class ImportantWarningsSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pending_payments: list[str] = Field(default_factory=list)
    missed_commitments: list[str] = Field(default_factory=list)
    unresolved_complaints: list[str] = Field(default_factory=list)
    urgent_matters: list[str] = Field(default_factory=list)


class UncertainItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phrase: str
    reason: str
    clarification_question: str


class VisitReportSchema(BaseModel):
    """Canonical structured report schema matching all Sunao AI requirements."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "2.0"
    visit_information: VisitInformation = Field(default_factory=VisitInformation)
    visit_summary: VisitSummarySection = Field(default_factory=VisitSummarySection)
    customer_requirements: CustomerRequirementsSection = Field(
        default_factory=CustomerRequirementsSection
    )
    orders: list[OrderItem] = Field(default_factory=list)
    payment_details: list[PaymentDetailItem] = Field(default_factory=list)
    commitments_made: list[CommitmentItem] = Field(default_factory=list)
    business_opportunities: BusinessOpportunitiesSection = Field(
        default_factory=BusinessOpportunitiesSection
    )
    action_items: list[ActionItemExtraction] = Field(default_factory=list)
    follow_up: FollowUpSection = Field(default_factory=FollowUpSection)
    important_warnings: ImportantWarningsSection = Field(default_factory=ImportantWarningsSection)
    detected_languages: list[str] = Field(default_factory=list)
    uncertain_or_unclear_items: list[UncertainItem] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    source_fact_grounding: list[str] = Field(default_factory=list)
    evidence_quotes: list[EvidenceQuote] = Field(default_factory=list)
    industry_details: IndustryDetails | None = None
