"""Authentication and user profile schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel

UserRole = Literal["admin", "manager", "field_executive"]
LanguagePref = Literal["english", "hindi", "hinglish"]


class RegisterRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    industry: str = Field(default="fmcg", max_length=80)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=40)
    preferred_language: LanguagePref = "hinglish"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class UserSummary(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID | None = None
    email: str
    full_name: str
    role: UserRole
    phone: str | None = None
    preferred_language: str
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserSummary
    organization_name: str
    is_demo: bool = False
    ai_configured: bool
