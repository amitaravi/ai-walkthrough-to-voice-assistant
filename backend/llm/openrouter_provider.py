"""
HybridProvider (named openrouter in LLM_PROVIDER setting) — truly free stack:
  transcribe()       → STT service (Faster-Whisper, local)
  analyse_frames()   → Gemini 2.0 Flash (Google AI free tier, 1500 req/day)
  synthesise_steps() → Llama 3.1 8B via Groq (free tier, 6000 req/day)
  embed()            → BAAI BGE via fastembed (local ONNX, no API call)
  respond()          → Llama 3.1 8B via Groq (free tier)
"""
import asyncio
import base64
import json
import logging
import re

from openai import AsyncOpenAI

from config import settings
from llm.provider import BaseLLMProvider, FrameAnalysis, Step, TranscriptResult

logger = logging.getLogger(__name__)

# ── Prompts (verbatim from PRD §7.2) ─────────────────────────────────────────

_FRAME_PROMPT = """\
Analyse this single mobile app screenshot and return ONE JSON object:
{"screen_name": str|null, "element_label": str|null, "element_type": str|null,
 "position": str|null, "action": str|null, "confidence": float}

screen_name: name of the app screen shown (e.g. "Home", "Booking"), or null.
element_label: label of any UI element being interacted with, or null.
element_type: "button", "field", "icon", "link", or null.
position: approximate position like "bottom-centre", "top-right", or null.
action: "tap", "swipe", "type", "scroll", or null.
confidence: 0.0–1.0.

Return ONLY the JSON object, no markdown, no explanation."""

# Maximum frames to send to the vision API per video (evenly sampled).
# Groq Llama 4 Scout fails on multi-image batches — we process 1 frame at a time.
_MAX_VISION_FRAMES = 10

_STEP_PROMPT = """\
Given a screen recording transcript (and optionally frame analysis), produce a numbered list
of user steps in clear, simple language suitable for a non-technical user.

If frame analysis is empty or unavailable, derive all steps from the transcript alone.

Each step: {step_number, instruction (max 15 words, imperative voice),
element_label (button/field the user interacts with, or null),
screen_context (where in the app this happens, or null)}

Avoid technical jargon. Use natural language as if speaking to someone on the phone.
Return ONLY a JSON object — no markdown, no explanation:
{"steps": [{"step_number": int, "instruction": str, "element_label": str|null, "screen_context": str|null}]}"""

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


def _strip_think(text: str) -> str:
    """Remove Qwen3 <think>…</think> reasoning blocks."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _parse_json(text: str) -> object:
    text = _strip_think(text)
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", text.strip()).strip()
    if not cleaned:
        return {}
    return json.loads(cleaned)


class OpenRouterProvider(BaseLLMProvider):
    def __init__(self) -> None:
        # Groq: OpenAI-compatible, free tier, fast LPU inference
        self._text_client = AsyncOpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.GROQ_API_KEY,
        )
        self._embed_model = None

    # ── Transcription — delegates to STT service ──────────────────────────────

    async def transcribe(self, audio_path: str, language: str = "en") -> TranscriptResult:
        from services.stt import transcribe_audio
        result = await transcribe_audio(audio_path, language_hint=language)
        return TranscriptResult(
            text=result.text,
            language=result.detected_language,
            segments=[],
        )

    # ── Vision — Llama 4 Scout via Groq, one frame at a time ────────────────────

    async def analyse_frames(
        self, frame_paths: list[str], prompt: str | None = None
    ) -> list[FrameAnalysis]:
        prompt = prompt or _FRAME_PROMPT

        # Evenly sample at most _MAX_VISION_FRAMES to stay within rate limits.
        # Groq Llama 4 Scout silently returns empty on multi-image requests,
        # so we process strictly one frame per API call.
        if len(frame_paths) > _MAX_VISION_FRAMES:
            step = len(frame_paths) / _MAX_VISION_FRAMES
            frame_paths = [frame_paths[round(i * step)] for i in range(_MAX_VISION_FRAMES)]

        all_analyses: list[FrameAnalysis] = []

        for i, fp in enumerate(frame_paths):
            try:
                with open(fp, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode()

                content: list[dict] = [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ]
                logger.info(
                    "Groq vision: frame %d/%d  model=%s",
                    i + 1, len(frame_paths), settings.GROQ_VISION_MODEL,
                )
                response = await self._text_client.chat.completions.create(
                    model=settings.GROQ_VISION_MODEL,
                    messages=[{"role": "user", "content": content}],
                    max_tokens=300,
                )
                raw = response.choices[0].message.content or "{}"
                if not raw.strip():
                    logger.warning("Groq vision frame %d: empty response", i)
                    continue
                item = _parse_json(raw)
                if not isinstance(item, dict):
                    continue
                all_analyses.append(FrameAnalysis(
                    frame_index=i,
                    screen_name=item.get("screen_name"),
                    element_label=item.get("element_label"),
                    element_type=item.get("element_type"),
                    position=item.get("position"),
                    action=item.get("action"),
                    confidence=float(item.get("confidence", 0.8)),
                ))
            except Exception as exc:
                logger.warning("Groq vision frame %d skipped: %s", i, exc)

            # Small pause to stay within Groq's free-tier rate limit
            if i < len(frame_paths) - 1:
                await asyncio.sleep(0.3)

        if not all_analyses:
            logger.warning(
                "Groq vision: all frames returned empty — proceeding with transcript-only synthesis"
            )
        else:
            logger.info("Groq vision: %d/%d frames analysed", len(all_analyses), len(frame_paths))
        return all_analyses

    # ── Step synthesis — Qwen3 via OpenRouter ─────────────────────────────────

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

            dom_context = ""
            if interaction_log and interaction_log.get("events"):
                dom_lines: list[str] = []
                for ev in interaction_log["events"][:50]:
                    label = ev.get("aria") or ev.get("text") or ev.get("tag", "")
                    if label:
                        dom_lines.append(
                            f"- {ev.get('action', 'click')} on '{label}' (t={ev.get('t', '')}ms)"
                        )
                if dom_lines:
                    dom_context = (
                        "\n\nDOM interaction log (prefer these element labels):\n"
                        + "\n".join(dom_lines)
                    )

            user_content = (
                f"Transcript:\n{transcript.text}\n\n"
                f"Frame analysis (JSON):\n{frames_summary}"
                + dom_context
            )
            logger.info("Groq: synthesising steps  model=%s", settings.GROQ_TEXT_MODEL)
            response = await self._text_client.chat.completions.create(
                model=settings.GROQ_TEXT_MODEL,
                messages=[
                    {"role": "system", "content": _STEP_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                max_tokens=2000,
            )
            raw = _strip_think(response.choices[0].message.content or '{"steps":[]}')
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
            logger.error("Llama step synthesis failed: %s", exc)
            raise RuntimeError(f"Step synthesis failed: {exc}") from exc

    # ── Embeddings — BAAI BGE via fastembed (local ONNX) ──────────────────────

    def _get_embed_model(self):
        if self._embed_model is None:
            from fastembed import TextEmbedding
            logger.info("Loading BGE model: %s", settings.BGE_MODEL)
            self._embed_model = TextEmbedding(model_name=settings.BGE_MODEL)
            logger.info("BGE model ready")
        return self._embed_model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        logger.info("BGE embedding: %d texts  model=%s", len(texts), settings.BGE_MODEL)

        def _run() -> list[list[float]]:
            model = self._get_embed_model()
            return [e.tolist() for e in model.embed(texts)]

        return await asyncio.to_thread(_run)

    # ── Response generation — Qwen3 via OpenRouter ────────────────────────────

    async def respond(self, query: str, context: str, language: str = "en") -> str:
        try:
            prompt = _RESPOND_PROMPT.format(query=query, context=context, language=language)
            logger.info(
                "Groq: generating response  lang=%s  model=%s",
                language, settings.GROQ_TEXT_MODEL,
            )
            response = await self._text_client.chat.completions.create(
                model=settings.GROQ_TEXT_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
            )
            return _strip_think(response.choices[0].message.content or "")
        except Exception as exc:
            logger.error("Llama RAG respond failed: %s", exc)
            raise RuntimeError(f"RAG response generation failed: {exc}") from exc
