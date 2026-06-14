from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class TranscriptResult:
    text: str
    language: str
    segments: list[dict] = field(default_factory=list)


@dataclass
class FrameAnalysis:
    frame_index: int
    screen_name: str | None
    element_label: str | None
    element_type: str | None
    position: str | None
    action: str | None
    confidence: float


@dataclass
class Step:
    step_number: int
    instruction: str
    element_label: str | None
    screen_context: str | None


class BaseLLMProvider(ABC):
    @abstractmethod
    async def transcribe(self, audio_path: str, language: str = "en") -> TranscriptResult:
        ...

    @abstractmethod
    async def analyse_frames(
        self, frame_paths: list[str], prompt: str | None = None
    ) -> list[FrameAnalysis]:
        ...

    @abstractmethod
    async def synthesise_steps(
        self,
        transcript: TranscriptResult,
        frame_analyses: list[FrameAnalysis],
        interaction_log: dict | None = None,
    ) -> list[Step]:
        ...

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        ...

    @abstractmethod
    async def respond(self, query: str, context: str, language: str = "en") -> str:
        ...


_provider: "BaseLLMProvider | None" = None


def get_provider() -> "BaseLLMProvider":
    global _provider
    if _provider is None:
        from config import settings

        name = settings.LLM_PROVIDER.lower()
        if name == "openai":
            from llm.openai_provider import OpenAIProvider
            _provider = OpenAIProvider()
        elif name == "openrouter":
            from llm.openrouter_provider import OpenRouterProvider
            _provider = OpenRouterProvider()
        elif name == "ollama":
            from llm.ollama_provider import OllamaProvider
            _provider = OllamaProvider()
        else:
            from llm.mock_provider import MockProvider
            _provider = MockProvider()
    return _provider
