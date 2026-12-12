"""FastAPI entrypoint for the AI Voice Receptionist backend.

Phase 4: business onboarding + receptionist configuration on top of the
Phase 3 authentication and multi-tenant foundation.
Phase 10: call history and analytics routers are registered.
Phase 11: telephony router (phone numbers, Exotel callback and call stream); inert unless
TELEPHONY_PROVIDER=exotel and WEBHOOK_SECRET are configured.
Phase 15: staging is hardened like production; optional error monitoring (SENTRY_DSN).
"""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.core.config import INSECURE_DEFAULT_JWT_SECRET, get_settings
from app.core.db import check_mongo, close_client, ensure_indexes, get_database
from app.core.monitoring import init_error_monitoring
from app.core.security_middleware import install_security
from app.modules.agents.router import router as agent_router
from app.modules.analytics.router import router as analytics_router
from app.modules.appointments.router import router as appointments_router
from app.modules.authentication.router import router as auth_router
from app.modules.billing.router import router as billing_router
from app.modules.businesses.router import router as business_router
from app.modules.calls.router import router as calls_router
from app.modules.knowledge_base.router import router as knowledge_router
from app.modules.leads.router import router as crm_router
from app.modules.notifications import service as notification_service
from app.modules.notifications.router import router as notifications_router
from app.modules.organizations.router import router as organizations_router
from app.modules.receptionist.router import router as receptionist_router
from app.modules.telephony import service as telephony_service
from app.modules.telephony.router import router as telephony_router
from app.modules.voice.router import router as voice_router

settings = get_settings()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voice_receptionist")
init_error_monitoring(settings)  # does nothing unless SENTRY_DSN is set


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.is_hardened and (
        settings.jwt_secret == INSECURE_DEFAULT_JWT_SECRET or len(settings.jwt_secret) < 32
    ):
        raise RuntimeError("Set a strong JWT_SECRET (32+ characters) in production and staging")
    if settings.jwt_secret == INSECURE_DEFAULT_JWT_SECRET:
        logger.warning("JWT_SECRET is the insecure default. Set it in .env before real use.")

    try:
        await ensure_indexes(get_database())
        logger.info("MongoDB indexes ensured")
    except Exception as exc:  # noqa: BLE001 - app may start before MongoDB is set up
        logger.warning("Could not create MongoDB indexes (is MongoDB running?): %s", exc)

    warm_up = None
    if telephony_service.telephony_ready(settings):
        logger.info("Real phone calls are ENABLED (provider: %s)", settings.telephony_provider)
        warm_up = asyncio.create_task(telephony_service.warm_up_speech())
    elif settings.telephony_provider != "simulator":
        logger.warning("TELEPHONY_PROVIDER=%s but real calls are disabled: set WEBHOOK_SECRET "
                       "(24+ characters) and, in production, an https BACKEND_URL.",
                       settings.telephony_provider)
    notifier = asyncio.create_task(notification_service.worker(get_database()))
    yield
    notifier.cancel()
    if warm_up is not None:
        warm_up.cancel()
    close_client()


_public_docs = not settings.is_hardened  # API docs are hidden in production and staging
app = FastAPI(title="AI Voice Receptionist API", version="0.3.0", lifespan=lifespan,
              docs_url="/docs" if _public_docs else None, redoc_url=None,
              openapi_url="/openapi.json" if _public_docs else None)
install_security(app)  # added before CORS so error responses keep CORS headers

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],  # lets the dashboard read the call-history total
)

app.include_router(auth_router)
app.include_router(organizations_router)
app.include_router(business_router)
app.include_router(receptionist_router)
app.include_router(agent_router)
app.include_router(knowledge_router)
app.include_router(voice_router)
app.include_router(appointments_router)
app.include_router(crm_router)
app.include_router(calls_router)
app.include_router(analytics_router)
app.include_router(telephony_router)
app.include_router(notifications_router)
app.include_router(billing_router)


@app.get("/simulator", include_in_schema=False)
async def simulator() -> FileResponse:
    """Browser voice simulator (Phase 7). The API calls it makes still require login."""
    return FileResponse(Path(__file__).parent / "static" / "simulator.html")


@app.get("/health")
async def health() -> dict:
    """Reports API status and MongoDB connectivity."""
    mongo = await check_mongo(settings)
    return {
        "status": "ok" if mongo == "ok" else "degraded",
        "env": settings.app_env,
        "telephony_provider": settings.telephony_provider,
        "dependencies": {"mongodb": mongo},
    }
