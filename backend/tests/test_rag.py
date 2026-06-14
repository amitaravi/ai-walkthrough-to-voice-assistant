"""
RAG pipeline tests — run entirely offline using MockProvider + ephemeral ChromaDB.

    cd backend && python -m pytest tests/test_rag.py -v
"""
import chromadb
import pytest

from llm.mock_provider import MOCK_RESPONSE, MockProvider
from services.rag import _NO_GUIDANCE, query_knowledge_base

_STUB_EMBEDDING = [0.1] * 1536

# Ten Airtel seed steps (mirror of scripts/seed.py AIRTEL_STEPS)
_AIRTEL_STEPS = [
    (1,  "Open the Airtel Thanks app on your phone",               "Airtel Thanks App",   "App Launch"),
    (2,  "Tap the Payments icon at the bottom of the screen",      "Payments",            "Home Screen"),
    (3,  "Select Bill Payments from the payments menu",            "Bill Payments",       "Payments Menu"),
    (4,  "Choose Broadband or Landline as the bill category",      "Broadband / Landline","Bill Payments"),
    (5,  "Enter your Airtel account number in the text field",     "Account Number",      "Broadband Bill Payment"),
    (6,  "Tap Fetch Bill to retrieve your outstanding amount",     "Fetch Bill",          "Broadband Bill Payment"),
    (7,  "Review the outstanding bill amount shown on screen",     "Payment Amount",      "Bill Details"),
    (8,  "Tap Proceed to Pay to continue to payment options",      "Proceed to Pay",      "Bill Details"),
    (9,  "Select UPI and enter your UPI ID to pay",                "Pay",                 "UPI Payment"),
    (10, "Wait for the success screen with your transaction ID",   "Transaction ID",      "Payment Success"),
]

_CHROMA_SETTINGS = chromadb.Settings(anonymized_telemetry=False)


def _make_client() -> chromadb.ClientAPI:
    return chromadb.EphemeralClient(settings=_CHROMA_SETTINGS)


@pytest.fixture
def provider() -> MockProvider:
    return MockProvider()


@pytest.fixture
def one_step_collection():
    """Ephemeral collection containing only step 1 — guarantees deterministic matching."""
    col = _make_client().get_or_create_collection(
        "test_one_step", metadata={"hnsw:space": "cosine"}
    )
    step_no, instruction, element_label, screen_context = _AIRTEL_STEPS[0]
    col.add(
        ids=["step-1"],
        documents=[instruction],
        embeddings=[list(_STUB_EMBEDDING)],
        metadatas=[{
            "step_number": step_no,
            "element_label": element_label,
            "screen_context": screen_context,
            "lang": "en",
        }],
    )
    return col


@pytest.fixture
def empty_collection():
    """Ephemeral collection with no documents — guarantees no-match path."""
    return _make_client().get_or_create_collection(
        "test_empty", metadata={"hnsw:space": "cosine"}
    )


# ── Tests ─────────────────────────────────────────────────────────────────────

async def test_query_matches_seeded_step(provider, one_step_collection):
    result = await query_knowledge_base(
        app_id="00000000-0000-0000-0000-000000000001",
        query_text="How do I pay my Airtel bill?",
        language="en",
        provider=provider,
        collection=one_step_collection,
    )
    assert result.was_answered is True
    assert 1 in result.steps_matched, f"Expected step 1 in {result.steps_matched}"
    assert result.response_text == MOCK_RESPONSE


async def test_query_no_match_returns_guidance_message(provider, empty_collection):
    result = await query_knowledge_base(
        app_id="00000000-0000-0000-0000-000000000001",
        query_text="How do I cancel my subscription?",
        language="en",
        provider=provider,
        collection=empty_collection,
    )
    assert result.was_answered is False
    assert result.response_text == _NO_GUIDANCE
    assert result.steps_matched == []
    assert result.chroma_doc_ids == []


async def test_latency_ms_is_positive(provider, one_step_collection):
    result = await query_knowledge_base(
        app_id="00000000-0000-0000-0000-000000000001",
        query_text="Open the app",
        language="en",
        provider=provider,
        collection=one_step_collection,
    )
    assert result.latency_ms > 0


async def test_no_match_latency_is_positive(provider, empty_collection):
    result = await query_knowledge_base(
        app_id="00000000-0000-0000-0000-000000000001",
        query_text="Something with no match",
        language="en",
        provider=provider,
        collection=empty_collection,
    )
    assert result.latency_ms > 0


async def test_chroma_doc_ids_populated_on_match(provider, one_step_collection):
    result = await query_knowledge_base(
        app_id="00000000-0000-0000-0000-000000000001",
        query_text="Pay Airtel bill",
        language="en",
        provider=provider,
        collection=one_step_collection,
    )
    assert result.was_answered is True
    assert len(result.chroma_doc_ids) == len(result.steps_matched)
    assert all(isinstance(d, str) and len(d) > 0 for d in result.chroma_doc_ids)
