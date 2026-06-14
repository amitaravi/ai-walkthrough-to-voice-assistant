import logging
import time
import uuid
from dataclasses import dataclass
from typing import Optional

from chromadb import Collection

from config import settings
from llm.provider import BaseLLMProvider, get_provider
from services.vector_store import get_or_create_collection
from services.vector_store import query as chroma_query

logger = logging.getLogger(__name__)

_NO_GUIDANCE = "I don't have guidance for that yet — please contact support."


@dataclass
class QueryResult:
    response_text: str
    steps_matched: list[int]
    chroma_doc_ids: list[str]
    latency_ms: int
    was_answered: bool


def _no_guidance_result(t0: float) -> QueryResult:
    return QueryResult(
        response_text=_NO_GUIDANCE,
        steps_matched=[],
        chroma_doc_ids=[],
        latency_ms=int((time.monotonic() - t0) * 1000),
        was_answered=False,
    )


async def query_knowledge_base(
    app_id: str | uuid.UUID,
    query_text: str,
    language: str = "en",
    *,
    provider: Optional[BaseLLMProvider] = None,
    collection: Optional[Collection] = None,
) -> QueryResult:
    """
    Full RAG pipeline: embed → retrieve → assemble → respond.
    Returns a graceful no-guidance result on any ChromaDB error.
    """
    t0 = time.monotonic()

    _provider = provider or get_provider()

    # Resolve ChromaDB collection — graceful on failure, fall back to EN if needed
    if collection is None:
        try:
            collection = get_or_create_collection(app_id, language)
            if collection.count() == 0 and language != "en":
                logger.info(
                    "Collection for lang=%s is empty for app=%s — falling back to EN",
                    language, app_id,
                )
                collection = get_or_create_collection(app_id, "en")
        except Exception as exc:
            logger.warning(
                "ChromaDB collection unavailable for app=%s lang=%s: %s",
                app_id, language, exc,
            )
            return _no_guidance_result(t0)

    logger.info("RAG query: app=%s  lang=%s  text=%r", app_id, language, query_text[:80])

    # 1. Embed
    try:
        query_embedding = (await _provider.embed([query_text]))[0]
    except Exception as exc:
        logger.error("Embedding failed: %s", exc)
        return _no_guidance_result(t0)

    # 2. ChromaDB search — graceful on failure
    threshold = settings.RAG_SIMILARITY_THRESHOLD
    try:
        hits = chroma_query(collection, query_embedding, n_results=5, threshold=threshold)
    except Exception as exc:
        logger.warning("ChromaDB query error: %s — returning no-guidance", exc)
        hits = []

    if not hits:
        logger.info(
            "RAG: 0 results above threshold=%.2f  collection_size=%d",
            threshold, collection.count(),
        )
        return _no_guidance_result(t0)

    # 3. Assemble context ordered by step_number
    hits.sort(key=lambda h: h["metadata"].get("step_number", 0))
    context = "\n".join(
        f"Step {h['metadata'].get('step_number', '')}: {h['document']}"
        for h in hits
    )
    steps_matched = [int(h["metadata"].get("step_number", 0)) for h in hits]
    chroma_doc_ids = [h["chroma_doc_id"] for h in hits]
    logger.info("RAG: %d steps matched: %s", len(steps_matched), steps_matched)

    # 4. Generate response
    try:
        response_text = await _provider.respond(query_text, context, language)
    except Exception as exc:
        logger.error("LLM respond failed: %s", exc)
        return _no_guidance_result(t0)

    latency_ms = int((time.monotonic() - t0) * 1000)
    logger.info("RAG complete: latency=%d ms  answered=True", latency_ms)

    return QueryResult(
        response_text=response_text,
        steps_matched=steps_matched,
        chroma_doc_ids=chroma_doc_ids,
        latency_ms=latency_ms,
        was_answered=True,
    )
