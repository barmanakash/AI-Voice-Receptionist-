"""Request/response models for the business profile and onboarding."""
from datetime import date
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.business_types import BusinessCategory
from app.core.validators import (
    E164_PATTERN,
    TIME_PATTERN,
    sorted_non_overlapping,
    to_minutes,
)

Language = Literal["en", "hi"]


# ---------- Profile ----------
class Address(BaseModel):
    line1: str = Field("", max_length=200)
    line2: str = Field("", max_length=200)
    city: str = Field("", max_length=100)
    state: str = Field("", max_length=100)
    postal_code: str = Field("", max_length=12)
    country: str = Field("India", max_length=100)


class Contact(BaseModel):
    phone: str | None = Field(None, pattern=E164_PATTERN)
    email: EmailStr | None = None
    website: str | None = Field(None, max_length=200, pattern=r"^https?://")


class BusinessProfileUpdate(BaseModel):
    category: BusinessCategory
    name: str = Field(min_length=1, max_length=150)
    description: str = Field("", max_length=2000)
    address: Address = Field(default_factory=Address)
    contact: Contact = Field(default_factory=Contact)
    timezone: str = Field("Asia/Kolkata", max_length=64)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown timezone")
        return value


# ---------- Operating hours ----------
class TimeInterval(BaseModel):
    start: str = Field(pattern=TIME_PATTERN)
    end: str = Field(pattern=TIME_PATTERN)

    @model_validator(mode="after")
    def end_after_start(self):
        if to_minutes(self.end) <= to_minutes(self.start):
            raise ValueError("end must be after start")
        return self


class DayHours(BaseModel):
    day: int = Field(ge=0, le=6)  # 0 = Monday ... 6 = Sunday
    is_open: bool
    intervals: list[TimeInterval] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def check_intervals(self):
        if not self.is_open:
            self.intervals = []
            return self
        if not self.intervals:
            raise ValueError("Open days need at least one time interval")
        self.intervals = sorted_non_overlapping(self.intervals)
        return self


class OperatingHoursUpdate(BaseModel):
    days: list[DayHours] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def unique_days(self):
        days = [d.day for d in self.days]
        if len(days) != len(set(days)):
            raise ValueError("Each day may appear only once")
        return self


# ---------- Services ----------
class ServiceIn(BaseModel):
    id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field("", max_length=500)
    duration_minutes: int = Field(30, ge=5, le=480)
    price: float | None = Field(None, ge=0, le=10_000_000)
    currency: str = Field("INR", pattern=r"^[A-Z]{3}$")


class Service(ServiceIn):
    id: str


class ServicesUpdate(BaseModel):
    services: list[ServiceIn] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [s.id for s in self.services if s.id]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate service ids")
        return self


# ---------- Languages ----------
class LanguagesUpdate(BaseModel):
    languages: list[Language] = Field(min_length=1, max_length=2)
    primary_language: Language

    @model_validator(mode="after")
    def check(self):
        if len(self.languages) != len(set(self.languages)):
            raise ValueError("Duplicate languages")
        if self.primary_language not in self.languages:
            raise ValueError("primary_language must be one of languages")
        return self


# ---------- Booking rules ----------
class BookingRules(BaseModel):
    advance_notice_hours: int = Field(2, ge=0, le=720)
    max_advance_days: int = Field(30, ge=1, le=365)
    buffer_minutes: int = Field(0, ge=0, le=120)
    max_bookings_per_slot: int = Field(1, ge=1, le=50)
    breaks: list[TimeInterval] = Field(default_factory=list, max_length=5)
    holidays: list[date] = Field(default_factory=list, max_length=100)
    require_customer_phone: bool = True
    require_customer_email: bool = False

    @model_validator(mode="after")
    def check(self):
        self.breaks = sorted_non_overlapping(self.breaks)
        if len(self.holidays) != len(set(self.holidays)):
            raise ValueError("Duplicate holidays")
        self.holidays = sorted(self.holidays)
        return self


# ---------- Output ----------
class BusinessOut(BaseModel):
    id: str
    name: str
    category: BusinessCategory | None = None
    description: str = ""
    address: Address = Field(default_factory=Address)
    contact: Contact = Field(default_factory=Contact)
    timezone: str = "Asia/Kolkata"
    operating_hours: list[DayHours] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    primary_language: Language = "en"
    services: list[Service] = Field(default_factory=list)
    booking_rules: BookingRules = Field(default_factory=BookingRules)


class OnboardingStep(BaseModel):
    key: str
    title: str
    status: Literal["complete", "skipped", "pending"]


class OnboardingOut(BaseModel):
    steps: list[OnboardingStep]
    completed: int
    total: int
    percent: int
    next_step: str | None
    is_complete: bool


class BusinessTypeOut(BaseModel):
    key: str
    label: str
    appointment_label: str
    default_personality: str
    suggested_faq_topics: list[str]
