"""Text test endpoints for the agent."""
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.db import get_database
from app.modules.agents import service
from app.modules.agents.graph import get_llm
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.businesses.service import mark_step_complete

router = APIRouter(tags=["agent"])


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class TurnOut(BaseModel):
    session_id: str
    reply: str
    ended: bool
    escalated: bool


@router.post("/agent/test/sessions", response_model=TurnOut, status_code=201)
async def start(
    ctx: AuthContext = Depends(require_permission("receptionist:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await service.start_session(db, ctx.organization_id)


@router.post("/agent/test/sessions/{session_id}/messages", response_model=TurnOut)
async def message(
    session_id: str,
    body: MessageIn,
    ctx: AuthContext = Depends(require_permission("receptionist:manage")),
    db: AsyncIOMotorDatabase = Depends(get_database),
    llm=Depends(get_llm),
):
    turn = await service.send_message(db, ctx.organization_id, session_id, body.text, llm)
    await mark_step_complete(db, ctx.organization_id, "test_call")
    return turn
