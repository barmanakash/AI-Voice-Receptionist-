"""Request/response models for the AI receptionist configuration."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.validators import E164_PATTERN

Personality = Literal["professional", "friendly", "formal", "helpful", "conversational"]
ReceptionistLanguage = Literal["en", "hi", "auto"]  # "auto" = detect per caller (Phase 8)

PERSONALITY_PRESETS: dict[str, str] = {
    "professional": "Clear, polite and efficient. Gets to the point without being cold.",
    "friendly": "Warm and upbeat. Uses a casual, welcoming tone.",
    "formal": "Respectful and measured. Uses formal address and complete sentences.",
    "helpful": "Patient and supportive. Explains options and checks the caller understood.",
    "conversational": "Relaxed and natural, like a friendly person at the front desk.",
}


class FAQ(BaseModel):
    id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    question: str = Field(min_length=3, max_length=300)
    answer: str = Field(min_length=1, max_length=2000)


class FAQOut(FAQ):
    id: str


class ReceptionistCreate(BaseModel):
    """Only the name is required. Omitted fields get defaults from the business type."""

    name: str = Field(min_length=1, max_length=60)
    voice: str | None = Field(None, max_length=60)
    language: ReceptionistLanguage | None = None
    speaking_style: str | None = Field(None, max_length=300)
    personality: Personality | None = None
    welcome_message: str | None = Field(None, max_length=500)
    faqs: list[FAQ] | None = Field(None, max_length=200)
    escalation_instructions: str | None = Field(None, max_length=1500)
    max_call_duration_seconds: int | None = Field(None, ge=60, le=3600)
    fallback_response: str | None = Field(None, max_length=500)
    transfer_phone: str | None = Field(None, pattern=E164_PATTERN)


class ReceptionistUpdate(BaseModel):
    """Partial update: only the fields that are sent are changed."""

    name: str | None = Field(None, min_length=1, max_length=60)
    voice: str | None = Field(None, max_length=60)
    language: ReceptionistLanguage | None = None
    speaking_style: str | None = Field(None, max_length=300)
    personality: Personality | None = None
    welcome_message: str | None = Field(None, max_length=500)
    faqs: list[FAQ] | None = Field(None, max_length=200)
    escalation_instructions: str | None = Field(None, max_length=1500)
    max_call_duration_seconds: int | None = Field(None, ge=60, le=3600)
    fallback_response: str | None = Field(None, max_length=500)
    # Send null explicitly to remove the transfer number.
    transfer_phone: str | None = Field(None, pattern=E164_PATTERN)


class ReceptionistOut(BaseModel):
    id: str
    name: str
    voice: str
    language: ReceptionistLanguage
    speaking_style: str = ""
    personality: Personality
    welcome_message: str = ""
    faqs: list[FAQOut] = Field(default_factory=list)
    escalation_instructions: str = ""
    max_call_duration_seconds: int
    fallback_response: str = ""
    transfer_phone: str | None = None
    status: Literal["active", "inactive"]


class PresetOut(BaseModel):
    key: str
    description: str


class GreetingOut(BaseModel):
    greeting: str
    language: ReceptionistLanguage


class ActivationBlocked(BaseModel):
    message: str
    missing: list[str]
