import base64
import json
import logging
import re
from pathlib import Path

from openai import AsyncOpenAI

from config import settings
from llm.provider import BaseLLMProvider, FrameAnalysis, Step, TranscriptResult

logger = logging.getLogger(__name__)

# ── Prompts (verbatim from PRD.md § 7.2) ─────────────────────────────────────

_FRAME_PROMPT = """\
You are analysing a mobile app screen recording frame by frame.

For each frame, identify:
(1) the app screen name if visible
(2) any UI element being interacted with — its label, type (button/field/icon/link),
    and approximate screen position (top/middle/bottom + left/centre/right)
(3) the user action if any (tap, swipe, type, scroll)

Return a JSON object with key "frames" containing an array:
{"frames": [{"frame_index": int, "screen_name": str|null, "element_label": str|null,
             "element_type": str|null, "position": str|null, "action": str|null,
             "confidence": float}]}

If no interaction is visible, use null for element and action fields."""

_STEP_PROMPT = """\
Given a screen recording transcript and frame analysis, produce a numbered list
of user steps in clear, simple language suitable for a non-technical user.

Each step: {step_number, instruction (max 15 words, imperative voice),
element_label (what to tap/type), screen_context (where you are in the app)}

Avoid technical jargon. Use natural language as if speaking to someone on the phone.
Return a JSON object: {"steps": [{step_number, instruction, element_label, screen_context}]}"""

_RESPOND_PROMPT = """\
You are a friendly, helpful voice assistant for a mobile app.
The user has asked: {query}

Here are the relevant steps from the app guide:
{context}

Provide a clear, numbered, step-by-step answer in simple language.
Maximum 5 steps. No technical jargon.
If the steps don't cover the question, say:
"I don't have guidance for that yet — please contact support."
Language: {language}. Respond in that language only."""

# ─────────────────────────────────────────────────────────────────────────────


def _parse_json_text(text: str) -> object:
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", text.strip()).strip()
    return json.loads(cleaned)


def _mock() -> "BaseLLMProvider":
    from llm.mock_provider import MockProvider
    return MockProvider()


class OpenAIProvider(BaseLLMProvider):
    def __init__(self) -> None:
        self._client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def transcribe(self, audio_path: str, language: str = "en") -> TranscriptResult:
        try:
            logger.info("Whisper transcribing: %s", Path(audio_path).name)
            with open(audio_path, "rb") as f:
                response = await self._client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    language=language,
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                )
            segments = [
                {"start": s.start, "end": s.end, "text": s.text}
                for s in (response.segments or [])
            ]
            return TranscriptResult(
                text=response.text,
                language=response.language or language,
                segments=segments,
            )
        except Exception as exc:
            logger.warning("OpenAI transcribe failed — using mock: %s", exc)
            return await _mock().transcribe(audio_path, language)

    async def analyse_frames(
        self, frame_paths: list[str], prompt: str | None = None
    ) -> list[FrameAnalysis]:
        prompt = prompt or _FRAME_PROMPT
        all_analyses: list[FrameAnalysis] = []
        batch_size = 10

        for batch_start in range(0, len(frame_paths), batch_size):
            batch = frame_paths[batch_start : batch_start + batch_size]
            content: list[dict] = [{"type": "text", "text": prompt}]
            for fp in batch:
                with open(fp, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode()
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
                })

            try:
                logger.info("GPT-4o Vision: frames %d–%d", batch_start, batch_start + len(batch) - 1)
                response = await self._client.chat.completions.create(
                    model="gpt-4o",
                    messages=[{"role": "user", "content": content}],
                    max_tokens=2000,
                )
                raw = response.choices[0].message.content or "{}"
                parsed = _parse_json_text(raw)
                items: list[dict] = (
                    parsed if isinstance(parsed, list) else parsed.get("frames", [])
                )
                for i, item in enumerate(items):
                    all_analyses.append(FrameAnalysis(
                        frame_index=batch_start + i,
                        screen_name=item.get("screen_name"),
                        element_label=item.get("element_label"),
                        element_type=item.get("element_type"),
                        position=item.get("position"),
                        action=item.get("action"),
                        confidence=float(item.get("confidence", 0.8)),
                    ))
            except Exception as exc:
                logger.warning("GPT-4o Vision batch %d failed — using mock: %s", batch_start, exc)
                mock_frames = await _mock().analyse_frames(batch)
                all_analyses.extend(mock_frames)

        return all_analyses

    async def synthesise_steps(
        self,
        transcript: TranscriptResult,
        frame_analyses: list[FrameAnalysis],
        interaction_log: dict | None = None,
    ) -> list[Step]:
        try:
            frames_summary = json.dumps(
                [{"frame_index": fa.frame_index, "screen_name": fa.screen_name,
                  "element_label": fa.element_label, "action": fa.action}
                 for fa in frame_analyses],
                ensure_ascii=False,
            )

            # Merge DOM interaction log when available — prefer aria-label / visible
            # text from the DOM over Vision-inferred labels (more accurate).
            dom_context = ""
            if interaction_log and interaction_log.get("events"):
                dom_lines: list[str] = []
                for ev in interaction_log["events"][:50]:  # cap to avoid bloating prompt
                    label = ev.get("aria") or ev.get("text") or ev.get("tag", "")
                    if label:
                        ts = ev.get("t", "")
                        dom_lines.append(f"- {ev.get('action', 'click')} on '{label}' (t={ts}ms)")
                if dom_lines:
                    dom_context = (
                        "\n\nDOM interaction log (prefer these element labels over "
                        "Vision-detected labels — they come directly from the page DOM):\n"
                        + "\n".join(dom_lines)
                    )

            user_content = (
                f"Transcript:\n{transcript.text}\n\n"
                f"Frame analysis (JSON):\n{frames_summary}"
                + dom_context
            )
            logger.info(
                "GPT-4o: synthesising steps (dom_events=%d)",
                len(interaction_log.get("events", [])) if interaction_log else 0,
            )
            response = await self._client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": _STEP_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                max_tokens=2000,
            )
            raw = response.choices[0].message.content or '{"steps":[]}'
            parsed = json.loads(raw)
            items: list[dict] = parsed.get("steps", parsed) if isinstance(parsed, dict) else parsed
            return [
                Step(
                    step_number=item.get("step_number", i + 1),
                    instruction=item.get("instruction", ""),
                    element_label=item.get("element_label"),
                    screen_context=item.get("screen_context"),
                )
                for i, item in enumerate(items)
            ]
        except Exception as exc:
            logger.warning("GPT-4o synthesise_steps failed — using mock: %s", exc)
            return await _mock().synthesise_steps(transcript, frame_analyses, interaction_log)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            logger.info("Embedding %d texts", len(texts))
            response = await self._client.embeddings.create(
                model="text-embedding-3-small",
                input=texts,
            )
            return [item.embedding for item in response.data]
        except Exception as exc:
            logger.warning("OpenAI embed failed — using mock: %s", exc)
            return await _mock().embed(texts)

    async def respond(self, query: str, context: str, language: str = "en") -> str:
        try:
            prompt = _RESPOND_PROMPT.format(query=query, context=context, language=language)
            logger.info("GPT-4o: generating response (lang=%s)", language)
            response = await self._client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
            )
            return response.choices[0].message.content or ""
        except Exception as exc:
            logger.warning("GPT-4o respond failed — using mock: %s", exc)
            return await _mock().respond(query, context, language)
