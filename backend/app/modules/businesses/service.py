"""Business profile and onboarding logic.

Purpose: one business profile per organization, section-by-section updates,
and onboarding progress calculation.

All access goes through TenantCollection so queries are always scoped to the
authenticated organization.
Stored payloads are produced with model_dump(mode="json") so dates/enums are plain
JSON types that MongoDB can store.
"""
import uuid

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.modules.businesses.schemas import (
    Address,
    BookingRules,
    BusinessOut,
    BusinessProfileUpdate,
    Contact,
    DayHours,
    LanguagesUpdate,
    OnboardingOut,
    OnboardingStep,
    OperatingHoursUpdate,
    ServicesUpdate,
)

# Onboarding steps shown to the owner. The 12 items in the product spec are grouped:
# category + name + address + contact form one "business_profile" step.
ONBOARDING_STEPS = [
    ("business_profile", "Business profile"),
    ("operating_hours", "Operating hours"),
    ("services", "Services and pricing"),
    ("languages", "Languages"),
    ("receptionist", "AI receptionist"),
    ("knowledge_base", "Business documents"),
    ("booking_rules", "Booking rules"),
    ("phone_number", "Phone number"),
    ("test_call", "Test the receptionist"),
]
# Steps completed by later phases (knowledge base, telephony, voice tests).
# Until those exist, the owner may skip them.
SKIPPABLE_STEPS = {"knowledge_base", "phone_number", "test_call"}


def _col(db: AsyncIOMotorDatabase, org_id: ObjectId) -> TenantCollection:
    return TenantCollection(db.businesses, org_id)


def _default_business(org_name: str) -> dict:
    now = utcnow()
    return {
        "name": org_name,
        "category": None,
        "description": "",
        "address": Address().model_dump(mode="json"),
        "contact": Contact().model_dump(mode="json"),
        "timezone": "Asia/Kolkata",
        # All days closed until the owner sets real hours.
        "operating_hours": [
            DayHours(day=d, is_open=False).model_dump(mode="json") for d in range(7)
        ],
        "languages": ["en", "hi"],
        "primary_language": "en",
        "services": [],
        "booking_rules": BookingRules().model_dump(mode="json"),
        "configured_sections": [],
        "completed_steps": [],
        "skipped_steps": [],
        "created_at": now,
        "updated_at": now,
    }


async def get_or_create_business(db: AsyncIOMotorDatabase, org_id: ObjectId) -> dict:
    col = _col(db, org_id)
    doc = await col.find_one()
    if doc:
        return doc
    org = await db.organizations.find_one({"_id": org_id})
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    try:
        await col.insert_one(_default_business(org["name"]))
    except DuplicateKeyError:
        pass  # another request created it first
    return await col.find_one()


def to_business_out(doc: dict) -> BusinessOut:
    return BusinessOut.model_validate({**doc, "id": str(doc["_id"])})


async def _save_section(
    db: AsyncIOMotorDatabase, org_id: ObjectId, section: str, fields: dict
) -> dict:
    await get_or_create_business(db, org_id)
    col = _col(db, org_id)
    await col.update_one(
        {},
        {
            "$set": {**fields, "updated_at": utcnow()},
            "$addToSet": {"configured_sections": section},
        },
    )
    return await col.find_one()


async def update_profile(db, org_id: ObjectId, data: BusinessProfileUpdate) -> dict:
    return await _save_section(
        db, org_id, "business_profile", data.model_dump(mode="json")
    )


async def update_hours(db, org_id: ObjectId, data: OperatingHoursUpdate) -> dict:
    by_day = {d.day: d for d in data.days}
    # Always store all 7 days; days not sent are closed.
    full_week = [
        by_day.get(day, DayHours(day=day, is_open=False)).model_dump(mode="json")
        for day in range(7)
    ]
    return await _save_section(db, org_id, "operating_hours", {"operating_hours": full_week})


async def update_services(db, org_id: ObjectId, data: ServicesUpdate) -> dict:
    services = []
    for item in data.services:
        record = item.model_dump(mode="json")
        record["id"] = item.id or uuid.uuid4().hex
        services.append(record)
    return await _save_section(db, org_id, "services", {"services": services})


async def update_languages(db, org_id: ObjectId, data: LanguagesUpdate) -> dict:
    return await _save_section(
        db,
        org_id,
        "languages",
        {"languages": data.languages, "primary_language": data.primary_language},
    )


async def update_booking_rules(db, org_id: ObjectId, data: BookingRules) -> dict:
    return await _save_section(
        db, org_id, "booking_rules", {"booking_rules": data.model_dump(mode="json")}
    )


# ---------- Onboarding ----------
def _is_step_complete(key: str, business: dict, has_receptionist: bool) -> bool:
    configured = set(business.get("configured_sections", []))
    if key == "business_profile":
        address = business.get("address", {})
        contact = business.get("contact", {})
        return bool(
            business.get("category")
            and address.get("line1")
            and address.get("city")
            and contact.get("phone")
        )
    if key == "operating_hours":
        return any(d.get("is_open") for d in business.get("operating_hours", []))
    if key == "services":
        return len(business.get("services", [])) > 0
    if key == "languages":
        return "languages" in configured
    if key == "receptionist":
        return has_receptionist
    if key == "booking_rules":
        return "booking_rules" in configured
    # Steps owned by later phases are marked via mark_step_complete().
    return key in business.get("completed_steps", [])


async def compute_onboarding(db: AsyncIOMotorDatabase, org_id: ObjectId) -> OnboardingOut:
    business = await get_or_create_business(db, org_id)
    has_receptionist = await TenantCollection(db.receptionists, org_id).count() > 0
    skipped = set(business.get("skipped_steps", []))

    steps: list[OnboardingStep] = []
    for key, title in ONBOARDING_STEPS:
        if _is_step_complete(key, business, has_receptionist):
            step_status = "complete"
        elif key in skipped:
            step_status = "skipped"
        else:
            step_status = "pending"
        steps.append(OnboardingStep(key=key, title=title, status=step_status))

    done = sum(1 for s in steps if s.status == "complete")
    pending = [s.key for s in steps if s.status == "pending"]
    return OnboardingOut(
        steps=steps,
        completed=done,
        total=len(steps),
        percent=int(done * 100 / len(steps)),
        next_step=pending[0] if pending else None,
        is_complete=not pending,
    )


async def skip_step(db: AsyncIOMotorDatabase, org_id: ObjectId, step: str) -> None:
    if step not in SKIPPABLE_STEPS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This step cannot be skipped")
    await get_or_create_business(db, org_id)
    await _col(db, org_id).update_one(
        {}, {"$addToSet": {"skipped_steps": step}, "$set": {"updated_at": utcnow()}}
    )


async def mark_step_complete(db: AsyncIOMotorDatabase, org_id: ObjectId, step: str) -> None:
    """Called by later phases (knowledge base, telephony, voice test) when they finish."""
    await get_or_create_business(db, org_id)
    await _col(db, org_id).update_one(
        {}, {"$addToSet": {"completed_steps": step}, "$set": {"updated_at": utcnow()}}
    )
