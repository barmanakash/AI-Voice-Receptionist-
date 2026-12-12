"""Receptionist configuration logic.

Purpose: create/update the AI receptionist, build the (always AI-disclosing) greeting,
and gate activation on a minimally configured business.

The receptionist never gets invented business facts: defaults only cover tone,
escalation behaviour and a polite fallback (see core/business_types.py).
"""
import uuid

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.core.business_types import get_type_info
from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.modules.businesses.service import get_or_create_business
from app.modules.receptionist.schemas import (
    ReceptionistCreate,
    ReceptionistOut,
    ReceptionistUpdate,
)

# Callers must always be told they are talking to an AI.
DISCLOSURE = {
    "en": "This call is answered by an AI assistant.",
    "hi": "यह कॉल एक एआई सहायक द्वारा उठाई जा रही है।",
}
DEFAULT_WELCOME = {
    "en": "Hello, thank you for calling {business}. I'm {name}.",
    "hi": "नमस्ते, {business} में कॉल करने के लिए धन्यवाद। मैं {name} हूँ।",
}


def _col(db: AsyncIOMotorDatabase, org_id: ObjectId) -> TenantCollection:
    return TenantCollection(db.receptionists, org_id)


def build_greeting(
    *, welcome_message: str, business_name: str, receptionist_name: str, language: str
) -> str:
    """Welcome message + mandatory AI disclosure. Placeholders: {business}, {name}."""
    lang = "en" if language == "auto" else language
    template = (welcome_message or "").strip() or DEFAULT_WELCOME[lang]
    # Plain replace (not str.format) so owner-written text can never break or inject.
    text = template.replace("{business}", business_name).replace("{name}", receptionist_name)
    if language == "auto":
        disclosure = f"{DISCLOSURE['en']} {DISCLOSURE['hi']}"
    else:
        disclosure = DISCLOSURE[lang]
    return f"{text} {disclosure}"


def activation_gaps(business: dict) -> list[str]:
    """What is still missing before the receptionist may take real calls."""
    missing = []
    if not business.get("category"):
        missing.append("business_category")
    if not any(d.get("is_open") for d in business.get("operating_hours", [])):
        missing.append("operating_hours")
    if not business.get("services"):
        missing.append("services")
    return missing


def _with_faq_ids(faqs: list[dict]) -> list[dict]:
    return [{**f, "id": f.get("id") or uuid.uuid4().hex} for f in faqs]


def _check_language_supported(business: dict, language: str | None) -> None:
    """A receptionist may only speak a language the business has enabled.

    "auto" is always allowed: it detects the caller's language among the enabled ones.
    """
    if language is None or language == "auto":
        return
    if language not in business.get("languages", []):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Language '{language}' is not enabled for this business. "
            "Add it under the business languages first.",
        )


def to_receptionist_out(doc: dict) -> ReceptionistOut:
    return ReceptionistOut.model_validate({**doc, "id": str(doc["_id"])})


async def get_receptionist(db: AsyncIOMotorDatabase, org_id: ObjectId) -> dict:
    doc = await _col(db, org_id).find_one()
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Receptionist not set up yet")
    return doc


async def create_receptionist(
    db: AsyncIOMotorDatabase, org_id: ObjectId, data: ReceptionistCreate
) -> dict:
    col = _col(db, org_id)
    if await col.find_one():
        raise HTTPException(status.HTTP_409_CONFLICT, "Receptionist already exists")

    business = await get_or_create_business(db, org_id)
    info = get_type_info(business.get("category"))
    languages = business.get("languages", ["en", "hi"])
    default_language = "auto" if len(languages) > 1 else languages[0]

    given = data.model_dump(mode="json", exclude_none=True)
    _check_language_supported(business, given.get("language"))
    now = utcnow()
    doc = {
        "voice": "default",
        "language": default_language,
        "speaking_style": "",
        "personality": info["default_personality"],
        "welcome_message": "",
        "faqs": [],
        "escalation_instructions": info["escalation_instructions"],
        "max_call_duration_seconds": 600,
        "fallback_response": info["fallback_response"],
        "transfer_phone": None,
        **given,
        "status": "inactive",
        "created_at": now,
        "updated_at": now,
    }
    doc["faqs"] = _with_faq_ids(doc["faqs"])
    try:
        await col.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Receptionist already exists")
    return await col.find_one()


async def update_receptionist(
    db: AsyncIOMotorDatabase, org_id: ObjectId, data: ReceptionistUpdate
) -> dict:
    await get_receptionist(db, org_id)  # 404 if missing
    sent = data.model_dump(mode="json", exclude_unset=True)
    # null clears only the transfer number; for other fields null means "leave unchanged".
    changes = {k: v for k, v in sent.items() if v is not None or k == "transfer_phone"}
    if "language" in changes:
        _check_language_supported(await get_or_create_business(db, org_id), changes["language"])
    if "faqs" in changes:
        changes["faqs"] = _with_faq_ids(changes["faqs"])
    if changes:
        changes["updated_at"] = utcnow()
        await _col(db, org_id).update_one({}, {"$set": changes})
    return await get_receptionist(db, org_id)


async def set_status(db: AsyncIOMotorDatabase, org_id: ObjectId, new_status: str) -> dict:
    await get_receptionist(db, org_id)
    if new_status == "active":
        business = await get_or_create_business(db, org_id)
        missing = activation_gaps(business)
        if missing:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {
                    "message": "Finish setting up your business before activating the receptionist",
                    "missing": missing,
                },
            )
    await _col(db, org_id).update_one(
        {}, {"$set": {"status": new_status, "updated_at": utcnow()}}
    )
    return await get_receptionist(db, org_id)


async def greeting_preview(db: AsyncIOMotorDatabase, org_id: ObjectId) -> tuple[str, str]:
    receptionist = await get_receptionist(db, org_id)
    business = await get_or_create_business(db, org_id)
    text = build_greeting(
        welcome_message=receptionist.get("welcome_message", ""),
        business_name=business["name"],
        receptionist_name=receptionist["name"],
        language=receptionist["language"],
    )
    return text, receptionist["language"]
