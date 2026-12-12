"""Text extraction, chunking and the vector store.

ChromaDB runs embedded; every query and delete is filtered by organization_id.
"""
import asyncio
import csv
import io
import logging
import zipfile
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger("voice_receptionist.knowledge")

ALLOWED_TYPES = {".pdf", ".docx", ".txt", ".csv"}
MAX_TEXT_CHARS = 500_000


def extract_text(data: bytes, suffix: str) -> str:
    if suffix == ".pdf":
        from pypdf import PdfReader

        if not data.startswith(b"%PDF"):
            raise ValueError("Not a valid PDF")
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    elif suffix == ".docx":
        from docx import Document

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 50_000_000:
                raise ValueError("Document is too large when unpacked")
        doc = Document(io.BytesIO(data))
        rows = [" | ".join(c.text for c in r.cells) for t in doc.tables for r in t.rows]
        text = "\n".join([p.text for p in doc.paragraphs] + rows)
    else:
        text = data.decode("utf-8-sig")
        if suffix == ".csv":
            text = "\n".join(" | ".join(row) for row in csv.reader(io.StringIO(text)))
    text = text.replace("\x00", "").strip()
    if not text:
        raise ValueError("No readable text found (scanned files are not supported)")
    return text[:MAX_TEXT_CHARS]


def chunk_text(text: str, size: int = 800, overlap: int = 120) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):  # prefer to break at a space or newline
            cut = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if cut > start + size // 2:
                end = cut
        chunks.append(text[start:end].strip())
        if end == len(text):
            break
        start = end - overlap
    return [c for c in chunks if c]


@lru_cache
def _collection():
    import chromadb

    path = Path(get_settings().chroma_path)
    path.mkdir(parents=True, exist_ok=True)
    (path / ".gitignore").write_text("*\n")  # never commit customer data
    client = chromadb.PersistentClient(path=str(path))
    return client.get_or_create_collection("knowledge", metadata={"hnsw:space": "cosine"})


def _embedder():
    from langchain_ollama import OllamaEmbeddings

    settings = get_settings()
    return OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url)


def _where(org_id: str, document_id: str) -> dict:
    return {"$and": [{"organization_id": org_id}, {"document_id": document_id}]}


async def delete_vectors(org_id: str, document_id: str) -> None:
    await asyncio.to_thread(lambda: _collection().delete(where=_where(org_id, document_id)))


async def index_document(org_id: str, document_id: str, filename: str, text: str) -> int:
    chunks = chunk_text(text)
    vectors = []
    for i in range(0, len(chunks), 32):
        vectors += await _embedder().aembed_documents(chunks[i : i + 32])
    await delete_vectors(org_id, document_id)
    meta = {"organization_id": org_id, "document_id": document_id, "filename": filename}
    await asyncio.to_thread(lambda: _collection().add(
        ids=[f"{document_id}:{i}" for i in range(len(chunks))],
        embeddings=vectors, documents=chunks, metadatas=[meta] * len(chunks)))
    return len(chunks)


async def search(org_id: str, query: str, limit: int = 3) -> list[dict]:
    """Returns matching passages with their source file, or [] if unavailable."""
    try:
        vector = await _embedder().aembed_query(query)
        result = await asyncio.to_thread(lambda: _collection().query(
            query_embeddings=[vector], n_results=limit, where={"organization_id": org_id}))
    except Exception:  # noqa: BLE001 - the call must go on without documents
        logger.exception("Knowledge search failed")
        return []
    max_distance = get_settings().knowledge_max_distance
    return [
        {"text": text, "source": meta["filename"]}
        for text, meta, distance in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0])
        if distance <= max_distance
    ]
