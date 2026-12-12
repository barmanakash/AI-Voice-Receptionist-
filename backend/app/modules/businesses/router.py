"""Business endpoints: profile, hours, services, languages, booking rules, onboarding."""
from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.business_types import BUSINESS_TYPES
from app.core.db import get_database
from app.modules.authentication.dependencies import (
    AuthContext,
    get_current_context,
    require_permission,
)
from app.modules.businesses import service
from app.modules.businesses.schemas import (
    BookingRules,
    BusinessOut,
    BusinessProfileUpdate,
    BusinessTypeOut,
    LanguagesUpdate,
    OnboardingOut,
    OperatingHoursUpdate,
    ServicesUpdate,
)

router = APIRouter(prefix="/business", tags=["business"])


@router.get("/types", response_model=list[BusinessTypeOut])
async def list_business_types(_: AuthContext = Depends(get_current_context)):
    """Business categories with their defaults and suggested FAQ topics."""
    return [
        BusinessTypeOut(
            key=category.value,
            label=info["label"],
            appointment_label=info["appointment_label"],
            default_personality=info["default_personality"],
            suggested_faq_topics=info["suggested_faq_topics"],
        )
        for category, info in BUSINESS_TYPES.items()
    ]


@router.get("", response_model=BusinessOut)
async def get_business(
    ctx: AuthContext = Depends(require_permission("org:read")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_business_out(await service.get_or_create_business(db, ctx.organization_id))


@router.put("/profile", response_model=BusinessOut)
async def update_profile(
    body: BusinessProfileUpdate,
    ctx: AuthContext = Depends(require_permission("org:update")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_business_out(await service.update_profile(db, ctx.organization_id, body))


@router.put("/hours", response_model=BusinessOut)
async def update_hours(
    body: OperatingHoursUpdate,
    ctx: AuthContext = Depends(require_permission("org:update")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_business_out(await service.update_hours(db, ctx.organization_id, body))


@router.put("/services", response_model=BusinessOut)
async def update_services(
    body: ServicesUpdate,
    ctx: AuthContext = Depends(require_permission("org:update")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_business_out(await service.update_services(db, ctx.organization_id, body))


@router.put("/languages", response_model=BusinessOut)
async def update_languages(
    body: LanguagesUpdate,
    ctx: AuthContext = Depends(require_permission("org:update")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_business_out(await service.update_languages(db, ctx.organization_id, body))


@router.put("/booking-rules", response_model=BusinessOut)
async def update_booking_rules(
    body: BookingRules,
    ctx: AuthContext = Depends(require_permission("org:update")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return service.to_business_out(
        await service.update_booking_rules(db, ctx.organization_id, body)
    )


@router.get("/onboarding", response_model=OnboardingOut)
async def get_onboarding(
    ctx: AuthContext = Depends(require_permission("org:read")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Progress, so an owner can resume an unfinished onboarding."""
    return await service.compute_onboarding(db, ctx.organization_id)


@router.post("/onboarding/steps/{step}/skip", response_model=OnboardingOut)
async def skip_onboarding_step(
    step: str,
    ctx: AuthContext = Depends(require_permission("org:update")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    await service.skip_step(db, ctx.organization_id, step)
    return await service.compute_onboarding(db, ctx.organization_id)
