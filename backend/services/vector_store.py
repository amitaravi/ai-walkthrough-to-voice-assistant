import logging
import os
import uuid
from typing import Any

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

import chromadb
from chromadb import Collection
from chromadb.config import Settings as ChromaSettings

from config import settings

logger = logging.getLogger(__name__)

_client: chromadb.ClientAPI | None = None


def _get_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        mode = settings.CHROMA_MODE.lower()
        _no_telemetry = ChromaSettings(anonymized_telemetry=False)
        if mode == "http":
            _client = chromadb.HttpClient(
                host=settings.CHROMA_HOST,
                port=settings.CHROMA_PORT,
                settings=_no_telemetry,
            )
        elif mode == "ephemeral":
            _client = chromadb.EphemeralClient(settings=_no_telemetry)
        else:
            _client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_PATH,
                settings=_no_telemetry,
            )
        logger.info("ChromaDB client: mode=%s", mode)
    return _client


def get_or_create_collection(app_id: str | uuid.UUID, lang: str = "en") -> Collection:
    """Return (or create) the collection for this app + language."""
    name = f"{settings.CHROMA_COLLECTION_PREFIX}{app_id}_{lang}"
    collection = _get_client().get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )
    logger.info("Collection '%s': %d docs", name, collection.count())
    return collection


def add_steps(
    collection: Collection,
    steps: list[dict[str, Any]],
    embeddings: list[list[float]],
    metadata: list[dict[str, Any]],
) -> list[str]:
    """Add step documents + embeddings; return the generated ChromaDB IDs."""
    ids = [str(uuid.uuid4()) for _ in steps]
    documents = [step["instruction"] for step in steps]
    collection.add(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadata,
    )
    logger.info("Added %d docs to '%s'", len(ids), collection.name)
    return ids


def query(
    collection: Collection,
    query_embedding: list[float],
    n_results: int = 5,
    threshold: float = 0.75,
) -> list[dict[str, Any]]:
    """
    Semantic search. Returns hits where cosine similarity >= threshold.
    Each hit: {chroma_doc_id, document, metadata, similarity}.
    """
    count = collection.count()
    if count == 0:
        return []

    actual_n = min(n_results, count)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=actual_n,
        include=["documents", "metadatas", "distances"],
    )

    docs = results["documents"][0] if results["documents"] else []
    metas = results["metadatas"][0] if results["metadatas"] else []
    dists = results["distances"][0] if results["distances"] else []
    ids = results["ids"][0] if results["ids"] else []

    hits: list[dict[str, Any]] = []
    for doc_id, doc, meta, dist in zip(ids, docs, metas, dists):
        similarity = 1.0 - dist  # cosine distance → similarity
        if similarity >= threshold:
            hits.append({
                "chroma_doc_id": doc_id,
                "document": doc,
                "metadata": meta,
                "similarity": round(similarity, 4),
            })

    logger.info(
        "ChromaDB query on '%s': %d/%d results above threshold %.2f",
        collection.name,
        len(hits),
        actual_n,
        threshold,
    )
    return hits
