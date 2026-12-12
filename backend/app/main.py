"""FastAPI entrypoint for the AI Voice Receptionist backend.

Phase 4: business onboarding + receptionist configuration on top of the
Phase 3 authentication and multi-tenant foundation.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.core.config import INSECURE_DEFAULT_JWT_SECRET, get_settings
from app.core.db import check_mongo, close_client, ensure_indexes, get_database
from app.modules.agents.router import router as agent_router
from app.modules.appointments.router import router as appointments_router
from app.modules.authentication.router import router as auth_router
from app.modules.businesses.router import router as business_router
from app.modules.knowledge_base.router import router as knowledge_router
from app.modules.leads.router import router as crm_router
from app.modules.organizations.router import router as organizations_router
from app.modules.receptionist.router import router as receptionist_router
from app.modules.voice.router import router as voice_router

settings = get_settings()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voice_receptionist")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env == "production" and (
        settings.jwt_secret == INSECURE_DEFAULT_JWT_SECRET or len(settings.jwt_secret) < 32
    ):
        raise RuntimeError("Set a strong JWT_SECRET (32+ characters) in production")
    if settings.jwt_secret == INSECURE_DEFAULT_JWT_SECRET:
        logger.warning("JWT_SECRET is the insecure default. Set it in .env before real use.")

    try:
        await ensure_indexes(get_database())
        logger.info("MongoDB indexes ensured")
    except Exception as exc:  # noqa: BLE001 - app may start before MongoDB is set up
        logger.warning("Could not create MongoDB indexes (is MongoDB running?): %s", exc)
    yield
    close_client()


app = FastAPI(title="AI Voice Receptionist API", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
