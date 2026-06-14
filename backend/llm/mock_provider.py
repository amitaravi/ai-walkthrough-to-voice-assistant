"""
MockProvider — deterministic, offline, Airtel-themed responses.

Customize MOCK_STEPS and MOCK_TRANSCRIPT below to match your demo scenario.
Set LLM_PROVIDER=mock in .env (or leave unset — mock is the default).
"""
import asyncio
import logging
from pathlib import Path

from llm.provider import BaseLLMProvider, FrameAnalysis, Step, TranscriptResult

logger = logging.getLogger(__name__)

# ── Customise these to change mock output ─────────────────────────────────────

MOCK_TRANSCRIPT = (
    "Open the Grab app. Tap Transport on the home screen. "
    "Tap Where to and type your destination. Select your destination from the suggestions. "
    "Check your pickup location on the map. Choose GrabCar as your ride type. "
    "Tap Book to confirm. Wait while Grab finds a driver. "
    "Track your driver on the map and meet them at the pickup point. "
    "After the trip, rate your driver."
)

MOCK_STEPS: list[Step] = [
    Step(1,  "Open the Grab app on your phone.",                                         "Grab App",           "App Launch"),
    Step(2,  "Tap 'Transport' on the home screen.",                                      "Transport",          "Home Screen"),
    Step(3,  "Tap the 'Where to?' field and type your destination.",                     "Where to?",          "Booking Screen"),
    Step(4,  "Select your destination from the suggestions that appear.",                "Destination",        "Search Results"),
    Step(5,  "Check that your pickup location on the map is correct.",                   "Pickup Pin",         "Map View"),
    Step(6,  "Choose your ride type — GrabCar, GrabBike, or GrabTaxi.",                 "Ride Type",          "Service Selection"),
    Step(7,  "Tap 'Book' to confirm and find a driver.",                                 "Book",               "Booking Confirmation"),
    Step(8,  "Wait while Grab matches you with a nearby driver.",                        "Finding Driver",     "Matching Screen"),
    Step(9,  "Track your driver on the map and meet them at the pickup point.",          "Driver Location",    "Live Tracking"),
    Step(10, "After your trip ends, rate your driver and your ride is complete.",        "Rate Driver",        "Trip Complete"),
]

MOCK_FRAME_ANALYSES: list[FrameAnalysis] = [
    FrameAnalysis(0,  "App Launch",          "Grab App",       "icon",   "middle-centre", "tap",  0.95),
    FrameAnalysis(1,  "Home Screen",         "Transport",      "button", "middle-centre", "tap",  0.93),
    FrameAnalysis(2,  "Booking Screen",      "Where to?",      "field",  "top-centre",    "type", 0.91),
    FrameAnalysis(3,  "Search Results",      "Destination",    "list",   "middle-centre", "tap",  0.90),
    FrameAnalysis(4,  "Map View",            "Pickup Pin",     "pin",    "middle-centre", "drag", 0.88),
    FrameAnalysis(5,  "Service Selection",   "Ride Type",      "button", "bottom-centre", "tap",  0.92),
    FrameAnalysis(6,  "Booking Confirmation","Book",           "button", "bottom-centre", "tap",  0.94),
    FrameAnalysis(7,  "Matching Screen",     "Finding Driver", "text",   "middle-centre", None,   0.85),
    FrameAnalysis(8,  "Live Tracking",       "Driver Location","map",    "middle-centre", None,   0.89),
    FrameAnalysis(9,  "Trip Complete",       "Rate Driver",    "button", "middle-centre", "tap",  0.96),
]

MOCK_RESPONSE = (
    "To book a Grab ride:\n"
    "1. Open the Grab app and tap 'Transport'.\n"
    "2. Tap 'Where to?' and enter your destination.\n"
    "3. Confirm your pickup location on the map.\n"
    "4. Choose your ride type — GrabCar, GrabBike, or GrabTaxi.\n"
    "5. Tap 'Book' — a driver will be matched and you can track them live."
)

# 1536-dim stub embedding (matches text-embedding-3-small dimensions)
_STUB_EMBEDDING: list[float] = [0.1] * 1536

# ──────────────────────────────────────────────────────────────────────────────


class MockProvider(BaseLLMProvider):
    async def transcribe(self, audio_path: str, language: str = "en") -> TranscriptResult:
        await asyncio.sleep(0.05)
        logger.info("[mock] transcribe: %s", Path(audio_path).name)
        return TranscriptResult(
            text=MOCK_TRANSCRIPT,
            language="en",
            segments=[{"start": 0.0, "end": 30.0, "text": MOCK_TRANSCRIPT}],
        )

    async def analyse_frames(
        self, frame_paths: list[str], prompt: str | None = None
    ) -> list[FrameAnalysis]:
        await asyncio.sleep(0.05)
        logger.info("[mock] analyse_frames: %d frames", len(frame_paths))
        pool = MOCK_FRAME_ANALYSES
        return [
            FrameAnalysis(
                frame_index=i,
                screen_name=pool[i % len(pool)].screen_name,
                element_label=pool[i % len(pool)].element_label,
                element_type=pool[i % len(pool)].element_type,
                position=pool[i % len(pool)].position,
                action=pool[i % len(pool)].action,
                confidence=pool[i % len(pool)].confidence,
            )
            for i in range(len(frame_paths))
        ]

    async def synthesise_steps(
        self,
        transcript: TranscriptResult,
        frame_analyses: list[FrameAnalysis],
        interaction_log: dict | None = None,
    ) -> list[Step]:
        await asyncio.sleep(0.05)
        n_events = len(interaction_log.get("events", [])) if interaction_log else 0
        logger.info("[mock] synthesise_steps (dom_events=%d)", n_events)
        return list(MOCK_STEPS)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        await asyncio.sleep(0.01)
        logger.info("[mock] embed: %d texts", len(texts))
        return [list(_STUB_EMBEDDING) for _ in texts]

    async def respond(self, query: str, context: str, language: str = "en") -> str:
        await asyncio.sleep(0.05)
        logger.info("[mock] respond: %r", query[:80])
        return MOCK_RESPONSE
