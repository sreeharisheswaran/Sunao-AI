"""Organization, team, and user management schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.auth import LanguagePref, UserRole
from app.schemas.common import ORMModel


class OrganizationOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    industry: str
    audio_retention_days: int
    transcript_retention_days: int
    created_at: datetime


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: str | None = Field(default=None, max_length=80)
    audio_retention_days: int | None = Field(default=None, ge=1, le=3650)
    transcript_retention_days: int | None = Field(default=None, ge=1, le=3650)


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    region: str = Field(default="General", max_length=120)
    manager_id: uuid.UUID | None = None


class TeamOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    region: str
    manager_id: uuid.UUID | None = None
    created_at: datetime


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    role: UserRole = "field_executive"
    team_id: uuid.UUID | None = None
    phone: str | None = Field(default=None, max_length=40)
    preferred_language: LanguagePref = "hinglish"


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    role: UserRole | None = None
    team_id: uuid.UUID | None = None
    phone: str | None = Field(default=None, max_length=40)
    preferred_language: LanguagePref | None = None
    is_active: bool | None = None
