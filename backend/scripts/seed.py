"""
Seed script — creates Demo Corp org, Airtel app, 10 KB entries, and 5 sample queries.

Run from backend/:
    python -m scripts.seed

Idempotent: safe to run multiple times.
"""
import asyncio
import hashlib
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func as sqlfunc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings
from models.app import App
from models.kb_entry import KBEntry
from models.org import Organisation
from models.query import Query
from models.video import KBVersion, Video
from llm.provider import get_provider
from services.vector_store import add_steps, get_or_create_collection

SEED_ORG_NAME = "Demo Corp"
SEED_APP_NAME = "Grab"

# ── Grab ride-booking steps ───────────────────────────────────────────────────
# (step_no, instruction_en, element_label, screen_context)
GRAB_STEPS: list[tuple[int, str, str, str]] = [
    (1,  "Open the Grab app on your phone.",                                         "Grab App",           "App Launch"),
    (2,  "Tap 'Transport' on the home screen.",                                      "Transport",          "Home Screen"),
    (3,  "Tap the 'Where to?' field and type your destination.",                     "Where to?",          "Booking Screen"),
    (4,  "Select your destination from the suggestions that appear.",                "Destination",        "Search Results"),
    (5,  "Check that your pickup location on the map is correct.",                   "Pickup Pin",         "Map View"),
    (6,  "Choose your ride type — GrabCar, GrabBike, or GrabTaxi.",                 "Ride Type",          "Service Selection"),
    (7,  "Tap 'Book' to confirm and find a driver.",                                 "Book",               "Booking Confirmation"),
    (8,  "Wait while Grab matches you with a nearby driver.",                        "Finding Driver",     "Matching Screen"),
    (9,  "Track your driver on the map and meet them at the pickup point.",          "Driver Location",    "Live Tracking"),
    (10, "After your trip ends, rate your driver and your ride is complete.",        "Rate Driver",        "Trip Complete"),
]

# Mock translated instructions (mirrors MockTranslationProvider suffix pattern)
GRAB_STEPS_HI = [f"{s[1]} [HI]" for s in GRAB_STEPS]
GRAB_STEPS_TA = [f"{s[1]} [TA]" for s in GRAB_STEPS]

# ── Realistic seed queries ────────────────────────────────────────────────────
SEED_QUERIES: list[dict] = [
    {
        "input_text": "How do I book a GrabCar?",
        "response_text": (
            "To book a GrabCar:\n"
            "1. Open the Grab app and tap 'Transport'.\n"
            "2. Tap 'Where to?' and enter your destination.\n"
            "3. Confirm your pickup location on the map.\n"
            "4. Select 'GrabCar' as your ride type.\n"
            "5. Tap 'Book' — a driver will be matched shortly."
        ),
        "steps_matched_count": 5,
        "was_answered": True,
        "latency_ms": 910,
    },
    {
        "input_text": "How do I enter my destination?",
        "response_text": (
            "Tap the 'Where to?' field at the top of the booking screen "
            "and type your destination. Select it from the list of suggestions that appears."
        ),
        "steps_matched_count": 2,
        "was_answered": True,
        "latency_ms": 760,
    },
    {
        "input_text": "How do I track my driver?",
        "response_text": (
            "After booking, your driver's location appears on the map in real time. "
            "Watch the map screen to see them approaching your pickup point."
        ),
        "steps_matched_count": 2,
        "was_answered": True,
        "latency_ms": 830,
    },
    {
        "input_text": "What ride types are available on Grab?",
        "response_text": (
            "Grab offers GrabCar, GrabBike, and GrabTaxi. "
            "After entering your destination, choose your preferred ride type before tapping 'Book'."
        ),
        "steps_matched_count": 3,
        "was_answered": True,
        "latency_ms": 990,
    },
    {
        "input_text": "Can I schedule a ride in advance?",
        "response_text": "I don't have guidance for that yet — please contact support.",
        "steps_matched_count": 0,
        "was_answered": False,
        "latency_ms": 420,
    },
]


async def seed(db: AsyncSession) -> None:
    # ── Organisation ──────────────────────────────────────────────────────────
    org = await db.scalar(select(Organisation).where(Organisation.name == SEED_ORG_NAME))
    if org:
        print(f"[seed] Org '{SEED_ORG_NAME}' already exists  id={org.id}")
    else:
        org = Organisation(
            name=SEED_ORG_NAME,
            api_key_hash=hashlib.sha256(settings.SEED_ORG_API_KEY.encode()).hexdigest(),
            plan="starter",
            primary_language="en",
        )
        db.add(org)
        await db.flush()
        print(f"[seed] Created org '{SEED_ORG_NAME}'  id={org.id}")

    # ── App ───────────────────────────────────────────────────────────────────
    app = await db.scalar(
        select(App).where(App.org_id == org.id, App.name == SEED_APP_NAME)
    )
    if app:
        print(f"[seed] App '{SEED_APP_NAME}' already exists  id={app.id}")
    else:
        app = App(
            org_id=org.id,
            name=SEED_APP_NAME,
            platform="android",
            description="Grab super-app for ride-hailing, food delivery, and payments",
            supported_languages=["en", "hi", "ta"],
        )
        db.add(app)
        await db.flush()
        print(f"[seed] Created app '{SEED_APP_NAME}'  id={app.id}")

    # ── KB entries (skip if already seeded) ───────────────────────────────────
    kb_count = await db.scalar(
        select(sqlfunc.count()).select_from(KBEntry).where(KBEntry.app_id == app.id)
    )
    if kb_count and kb_count > 0:
        print(f"[seed] {kb_count} KB entries already exist — skipping KB seed")
    else:
        # Seed video (marked completed — no real processing)
        video = Video(
            app_id=app.id,
            original_filename="grab_ride_booking_demo.mp4",
            storage_path=f"{settings.LOCAL_STORAGE_PATH}/seed/{app.id}/original.mp4",
            duration_seconds=95,
            file_size_bytes=12_000_000,
            status="completed",
            step_count=len(GRAB_STEPS),
            completed_at=datetime.now(timezone.utc),
        )
        db.add(video)
        await db.flush()

        kb_version = KBVersion(
            app_id=app.id, video_id=video.id, version_number=1, is_active=True
        )
        db.add(kb_version)
        await db.flush()
        app.active_version_id = kb_version.id

        for i, (step_no, instruction, element_label, screen_context) in enumerate(GRAB_STEPS):
            db.add(KBEntry(
                app_id=app.id,
                version_id=kb_version.id,
                step_number=step_no,
                instruction_en=instruction,
                instruction_hi=GRAB_STEPS_HI[i],
                instruction_ta=GRAB_STEPS_TA[i],
                element_label=element_label,
                screen_context=screen_context,
                audio_en_r2_key=f"mock/audio/{app.id}/step_{step_no}_en.mp3",
                audio_hi_r2_key=f"mock/audio/{app.id}/step_{step_no}_hi.mp3",
                audio_ta_r2_key=f"mock/audio/{app.id}/step_{step_no}_ta.mp3",
            ))
        await db.commit()
        print(f"[seed] Created {len(GRAB_STEPS)} KB entries (EN + HI + TA)")

        # Seed ChromaDB with real embeddings from the active provider so dimensions
        # always match whatever model is used at query time.
        provider = get_provider()
        for lang, step_texts in [
            ("en", [s[1] for s in GRAB_STEPS]),
            ("hi", GRAB_STEPS_HI),
            ("ta", GRAB_STEPS_TA),
        ]:
            collection = get_or_create_collection(app.id, lang)
            if collection.count() == 0:
                step_dicts = [{"instruction": t} for t in step_texts]
                embeddings = await provider.embed(step_texts)
                chroma_meta = [
                    {"step_number": s[0], "element_label": s[2], "screen_context": s[3],
                     "video_id": str(video.id), "lang": lang}
                    for s in GRAB_STEPS
                ]
                chroma_ids = add_steps(collection, step_dicts, embeddings, chroma_meta)

                if lang == "en":
                    # Back-fill chroma_doc_id_en on KB entries
                    result = await db.execute(
                        select(KBEntry).where(KBEntry.app_id == app.id).order_by(KBEntry.step_number)
                    )
                    for entry, cid in zip(result.scalars().all(), chroma_ids):
                        entry.chroma_doc_id_en = cid
                elif lang == "hi":
                    result = await db.execute(
                        select(KBEntry).where(KBEntry.app_id == app.id).order_by(KBEntry.step_number)
                    )
                    for entry, cid in zip(result.scalars().all(), chroma_ids):
                        entry.chroma_doc_id_hi = cid
                elif lang == "ta":
                    result = await db.execute(
                        select(KBEntry).where(KBEntry.app_id == app.id).order_by(KBEntry.step_number)
                    )
                    for entry, cid in zip(result.scalars().all(), chroma_ids):
                        entry.chroma_doc_id_ta = cid

                await db.commit()
                print(f"[seed] ChromaDB [{lang}]: {len(chroma_ids)} docs added")
            else:
                print(f"[seed] ChromaDB [{lang}]: {collection.count()} docs already exist — skipping")

    # ── Seed queries (skip if already present) ────────────────────────────────
    q_count = await db.scalar(
        select(sqlfunc.count()).select_from(Query).where(Query.app_id == app.id)
    )
    if q_count and q_count > 0:
        print(f"[seed] {q_count} queries already exist — skipping query seed")
    else:
        for q in SEED_QUERIES:
            db.add(Query(
                app_id=app.id,
                input_text=q["input_text"],
                input_language="en",
                response_text=q["response_text"],
                matched_step_ids=[],
                steps_matched_count=q["steps_matched_count"],
                was_answered=q["was_answered"],
                latency_ms=q["latency_ms"],
            ))
        await db.commit()
        print(f"[seed] Created {len(SEED_QUERIES)} sample queries")

    print(f"\n[seed] Done!")
    print(f"  API key  : {settings.SEED_ORG_API_KEY}")
    print(f"  org_id   : {org.id}")
    print(f"  app_id   : {app.id}")


async def main() -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    SessionFactory = async_sessionmaker(engine, expire_on_commit=False)
    async with SessionFactory() as db:
        await seed(db)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
