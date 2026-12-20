"""Customer and location schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

CustomerType = Literal["retail_shop", "pharmacy", "doctor", "insurance_site", "corporate", "other"]


class CustomerLocationCreate(BaseModel):
    label: str = Field(default="Primary Site", max_length=120)
    address: str = Field(min_length=2, max_length=500)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=24)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_primary: bool = True


class CustomerLocationOut(ORMModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    label: str
    address: str
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    is_primary: bool
    created_at: datetime


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    customer_type: CustomerType = "retail_shop"
    team_id: uuid.UUID | None = None
    assigned_executive_id: uuid.UUID | None = None
    contact_person: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = None
    city: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    customer_type: CustomerType | None = None
    team_id: uuid.UUID | None = None
    assigned_executive_id: uuid.UUID | None = None
    contact_person: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = None
    city: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class CustomerOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID | None = None
    assigned_executive_id: uuid.UUID | None = None
    name: str
    customer_type: str
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    city: str | None = None
    notes: str | None = None
    locations: list[CustomerLocationOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    visit_count: int = 0
    open_commitments_count: int = 0


class CustomerMatchCandidate(BaseModel):
    customer_id: uuid.UUID
    name: str
    customer_type: str
    city: str | None = None
    contact_person: str | None = None
    similarity_score: float
    match_reason: str


class CustomerMatchResponse(BaseModel):
    query: str
    exact_match: bool
    candidates: list[CustomerMatchCandidate]
    suggest_create_new: bool
