"""Upload, list, reprocess and delete business documents."""
import asyncio
import logging
from pathlib import Path

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import get_settings
from app.core.db import get_database
from app.core.security import utcnow
from app.core.tenant import TenantCollection
from app.modules.authentication.dependencies import AuthContext, require_permission
from app.modules.businesses.service import mark_step_complete
from app.modules.knowledge_base import store

logger = logging.getLogger("voice_receptionist.knowledge")
router = APIRouter(prefix="/knowledge", tags=["knowledge base"])
manage = require_permission("knowledge:manage")


def _out(doc: dict) -> dict:
    keys = ("filename", "status", "chunks", "error", "created_at")
    return {"id": str(doc["_id"]), **{k: doc.get(k) for k in keys}}


async def _find(col: TenantCollection, document_id: str) -> dict:
    try:
        doc = await col.find_one({"_id": ObjectId(document_id)})
    except InvalidId:
        doc = None
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


async def _process(db, org_id: ObjectId, document_id: ObjectId) -> None:
    col = TenantCollection(db.documents, org_id)
    doc = await col.find_one({"_id": document_id})
    if not doc:
        return
    try:
        count = await store.index_document(
            str(org_id), str(document_id), doc["filename"], doc["text"])
    except Exception:  # noqa: BLE001
        logger.exception("Indexing failed for document %s", document_id)
        await col.update_one({"_id": document_id}, {"$set": {
            "status": "failed", "error": "Indexing failed. Check the embedding model and retry."}})
        return
    if not await col.find_one({"_id": document_id}):  # deleted while indexing
        await store.delete_vectors(str(org_id), str(document_id))
        return
    await col.update_one({"_id": document_id},
                         {"$set": {"status": "ready", "chunks": count, "error": None}})
    await mark_step_complete(db, org_id, "knowledge_base")


@router.post("/documents", status_code=202)
async def upload(
    file: UploadFile,
    tasks: BackgroundTasks,
    ctx: AuthContext = Depends(manage),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    filename = Path(file.filename or "").name[:200]
    suffix = Path(filename).suffix.lower()
    if suffix not in store.ALLOWED_TYPES:
        raise HTTPException(415, "Upload a PDF, DOCX, TXT or CSV file")
    limit = get_settings().knowledge_max_file_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "File is too large")
    col = TenantCollection(db.documents, ctx.organization_id)
    if await col.count() >= get_settings().knowledge_max_documents:
        raise HTTPException(409, "Document limit reached")
    try:
        text = await asyncio.to_thread(store.extract_text, data, suffix)
    except Exception as exc:  # noqa: BLE001 - parsers raise many error types
        reason = str(exc) if type(exc) is ValueError else "Could not read this file"
        raise HTTPException(422, reason)
    document_id = await col.insert_one({
        "filename": filename, "text": text, "status": "processing", "chunks": 0,
        "error": None, "created_at": utcnow()})
    tasks.add_task(_process, db, ctx.organization_id, document_id)
    return _out(await col.find_one({"_id": document_id}))


@router.get("/documents")
async def list_documents(
    ctx: AuthContext = Depends(manage), db: AsyncIOMotorDatabase = Depends(get_database)
):
    col = TenantCollection(db.documents, ctx.organization_id)
    return [_out(d) for d in await col.find_many(sort=[("created_at", -1)])]


@router.post("/documents/{document_id}/reprocess", status_code=202)
async def reprocess(
    document_id: str,
    tasks: BackgroundTasks,
    ctx: AuthContext = Depends(manage),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    col = TenantCollection(db.documents, ctx.organization_id)
    doc = await _find(col, document_id)
    await col.update_one({"_id": doc["_id"]}, {"$set": {"status": "processing", "error": None}})
    tasks.add_task(_process, db, ctx.organization_id, doc["_id"])
    return _out(await _find(col, document_id))


@router.delete("/documents/{document_id}", status_code=204)
async def delete(
    document_id: str,
    ctx: AuthContext = Depends(manage),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    col = TenantCollection(db.documents, ctx.organization_id)
    doc = await _find(col, document_id)
    await store.delete_vectors(str(ctx.organization_id), document_id)
    await col.delete_one({"_id": doc["_id"]})


@router.get("/search")
async def search(q: str, ctx: AuthContext = Depends(manage)):
    return await store.search(str(ctx.organization_id), q[:300])
