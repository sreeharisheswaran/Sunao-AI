"""Follow-up message request schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class FollowUpGenerateRequest(BaseModel):
    channel: Literal["whatsapp", "sms", "email"] = "whatsapp"
    language: Literal["english", "hindi", "hinglish"] = "english"
    tone: Literal["professional", "friendly"] = "professional"
    custom_instruction: str | None = Field(default=None, max_length=300)


class FollowUpUpdateRequest(BaseModel):
    subject: str | None = Field(default=None, max_length=240)
    body: str = Field(min_length=1, max_length=5000)


class FollowUpAuthorizeRequest(BaseModel):
    explicit_authorization: bool = Field(
        description="Must be true to authorize message for manual use/sharing."
    )
    mark_sent_manually: bool = False
