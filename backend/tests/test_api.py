"""
End-to-end integration test: create app → upload video → list KB → query → analytics.

Uses SQLite in-memory DB + ephemeral ChromaDB + mock LLM — no external services needed.

    cd backend && python -m pytest tests/test_api.py -v
"""
import asyncio
import hashlib
import uuid

import chromadb
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings
from database import Base, get_db
from models.org import Organisation

_HEADERS = {"X-API-Key": settings.SEED_ORG_API_KEY}
_CHROMA_SETTINGS = chromadb.Settings(anonymized_telemetry=False)


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def client(monkeypatch):
    """
    Full FastAPI test client backed by:
      - SQLite in-memory database (all tables created fresh)
      - Ephemeral ChromaDB (no disk writes)
      - Mock LLM provider (no OpenAI calls)
      - Patched ffmpeg (no FFmpeg binary needed)
      - Patched storage (no disk writes)
    """
    # 1. SQLite engine + tables
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    TestFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # 2. Override FastAPI get_db dependency
    async def _override_db():
        async with TestFactory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    from main import app
    app.dependency_overrides[get_db] = _override_db

    # 3. Patch session factory used by video_processor (runs in Celery task context)
    import services.video_processor as vp
    monkeypatch.setattr(vp, "AsyncSessionFactory", TestFactory)

    # 4. Patch ffmpeg calls so no FFmpeg binary is needed
    async def _fake_audio(path, **kw):
        return path + ".wav"

    async def _fake_frames(path, **kw):
        return []

    monkeypatch.setattr(vp, "extract_audio", _fake_audio)
    monkeypatch.setattr(vp, "extract_frames", _fake_frames)

    # 5. Patch storage — skip disk writes, return a plausible path
    import services.storage as stor
    import routers.videos as rv

    class _FakeStorage:
        async def save(self, data, key):
            return key

        async def get_local_path(self, key):
            return f"/tmp/test/{key}"

        async def get_url(self, key, expiry_seconds=3600):
            return f"file:///tmp/test/{key}"

        async def delete(self, key):
            pass

    fake_storage = _FakeStorage()
    monkeypatch.setattr(stor, "storage", fake_storage)
    monkeypatch.setattr(rv, "storage", fake_storage)
    # Patch storage inside video_processor and tts (each holds a module-level reference)
    monkeypatch.setattr(vp, "storage", fake_storage)
    import services.tts as tts_mod
    monkeypatch.setattr(tts_mod, "storage", fake_storage)

    # 6. Patch process_video_task.delay to run the pipeline inline (no Celery broker).
    # delay() is normally sync; we schedule the coroutine on the running event loop
    # so it executes during the next await in the test (e.g. the status poll request).
    import worker as wk

    def _eager_delay(video_id_str: str) -> None:
        import asyncio as _asyncio
        import uuid as _uuid

        _asyncio.ensure_future(vp.process(_uuid.UUID(video_id_str)))

    monkeypatch.setattr(wk.process_video_task, "delay", _eager_delay)
    monkeypatch.setattr(rv, "process_video_task", wk.process_video_task)

    # 7. Ephemeral ChromaDB
    import services.vector_store as vs
    monkeypatch.setattr(vs, "_client", chromadb.EphemeralClient(settings=_CHROMA_SETTINGS))

    # 8. Force MockProvider regardless of LLM_PROVIDER in .env
    from llm.mock_provider import MockProvider
    import llm.provider as lp
    monkeypatch.setattr(lp, "_provider", MockProvider())

    # 9. Seed a test organisation in the in-memory DB
    async with TestFactory() as db:
        org = Organisation(
            name="Integration Test Org",
            api_key_hash=hashlib.sha256(settings.SEED_ORG_API_KEY.encode()).hexdigest(),
        )
        db.add(org)
        await db.commit()
        org_id = org.id

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=True)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        http._test_org_id = org_id  # stash for the test
        yield http

    app.dependency_overrides.clear()
    await engine.dispose()


# ── Integration test ──────────────────────────────────────────────────────────


async def test_full_api_flow(client: httpx.AsyncClient):
    org_id = client._test_org_id

    # ── 1. Create app ──────────────────────────────────────────────────────────
    resp = await client.post(
        f"/orgs/{org_id}/apps",
        json={"name": "E2E Test App", "platform": "android", "description": "Integration test app"},
        headers=_HEADERS,
    )
    assert resp.status_code == 201, resp.text
    app_data = resp.json()
    app_id = app_data["id"]
    assert app_data["name"] == "E2E Test App"

    # ── 2. Upload video — Celery task is patched to run via ensure_future ────────
    fake_mp4 = b"\x00" * 1024  # 1 KB placeholder — ffmpeg is patched
    resp = await client.post(
        f"/apps/{app_id}/videos/upload",
        headers=_HEADERS,
        files={"video_file": ("demo.mp4", fake_mp4, "video/mp4")},
    )
    assert resp.status_code == 202, resp.text
    video_id = resp.json()["video_id"]

    # Yield to the event loop so the patched delay coroutine (ensure_future) runs.
    # All providers are mocked so the 9-stage pipeline completes well within 0.5 s.
    await asyncio.sleep(0.5)

    # ── 3. Status should be completed (pipeline ran inline via ensure_future) ────
    resp = await client.get(
        f"/apps/{app_id}/videos/{video_id}/status",
        headers=_HEADERS,
    )
    assert resp.status_code == 200, resp.text
    status_data = resp.json()
    assert status_data["status"] == "completed", f"Expected completed, got: {status_data}"
    assert status_data["step_count"] == 10  # MockProvider always returns 10 steps

    # ── 4. List KB entries ────────────────────────────────────────────────────
    resp = await client.get(f"/apps/{app_id}/kb", headers=_HEADERS)
    assert resp.status_code == 200, resp.text
    entries = resp.json()
    assert len(entries) == 10
    assert entries[0]["step_number"] == 1
    assert entries[0]["instruction_en"] == "Open the Airtel Thanks app on your phone."

    # ── 5. Get single KB entry ────────────────────────────────────────────────
    entry_id = entries[0]["id"]
    resp = await client.get(f"/apps/{app_id}/kb/{entry_id}", headers=_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["id"] == entry_id

    # ── 6. Query the KB ───────────────────────────────────────────────────────
    resp = await client.post(
        f"/apps/{app_id}/query/text",
        json={"query": "How do I pay my electricity bill?", "language": "en"},
        headers=_HEADERS,
    )
    assert resp.status_code == 200, resp.text
    query_data = resp.json()
    assert len(query_data["steps_matched"]) > 0
    assert query_data["latency_ms"] > 0
    assert "Airtel" in query_data["response_text"]

    # ── 7. App detail includes updated counts ─────────────────────────────────
    resp = await client.get(f"/apps/{app_id}", headers=_HEADERS)
    assert resp.status_code == 200
    detail = resp.json()
    assert detail["kb_entry_count"] == 10
    assert detail["video_count"] == 1
    assert detail["query_count"] == 1

    # ── 8. Analytics overview ─────────────────────────────────────────────────
    resp = await client.get(f"/apps/{app_id}/analytics/overview", headers=_HEADERS)
    assert resp.status_code == 200, resp.text
    stats = resp.json()
    assert stats["total_queries"] == 1
    assert stats["answered_queries"] == 1
    assert stats["unanswered_queries"] == 0
    assert stats["kb_entry_count"] == 10
    assert stats["stale_entry_count"] == 0
    assert len(stats["top_questions"]) == 1
    assert stats["avg_latency_ms"] > 0

    # ── 9. notify-update marks KB as stale ────────────────────────────────────
    resp = await client.post(f"/apps/{app_id}/notify-update", headers=_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["stale_count"] == 10

    resp = await client.get(f"/apps/{app_id}/analytics/overview", headers=_HEADERS)
    assert resp.json()["stale_entry_count"] == 10

    # ── 10. Soft-delete a KB entry ────────────────────────────────────────────
    resp = await client.delete(f"/apps/{app_id}/kb/{entry_id}", headers=_HEADERS)
    assert resp.status_code == 204

    resp = await client.get(f"/apps/{app_id}/kb", headers=_HEADERS)
    assert len(resp.json()) == 9  # one deleted

    # ── 11. PATCH app ─────────────────────────────────────────────────────────
    resp = await client.patch(
        f"/apps/{app_id}",
        json={"name": "Renamed App"},
        headers=_HEADERS,
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Renamed App"
