from __future__ import annotations

import random
from pathlib import Path

from tech_english.config import (
    CONFIG_DIR,
    DEFAULT_EDGE_VOICE,
    DEFAULT_GEMINI_VOICE,
    EDGE_VOICES,
    GEMINI_VOICES,
    AppConfig,
)
from .base import AudioCache, TTSResult
from .providers import EdgeTTSProvider, GeminiTTSProvider, GoogleFallbackProvider


def resolve_voice(engine: str, voice_setting: str) -> str:
    if engine == "gemini":
        pool = [v for v, _ in GEMINI_VOICES if v != "random"]
        return random.choice(pool) if voice_setting == "random" else (voice_setting or DEFAULT_GEMINI_VOICE)
    pool = [v for v, _ in EDGE_VOICES if v != "random"]
    return random.choice(pool) if voice_setting == "random" else (voice_setting or DEFAULT_EDGE_VOICE)


class TTSService:
    """Orchestrates TTS providers (Strategy), local caching, and fallback chain."""

    def __init__(self, cache: AudioCache | None = None, fallback_dir: Path = CONFIG_DIR):
        self.cache = cache or AudioCache()
        self.fallback_dir = fallback_dir
        self._edge = EdgeTTSProvider()
        self._gtts = GoogleFallbackProvider()

    def synthesize(self, text: str, config: AppConfig) -> TTSResult:
        warning: str | None = None

        # 1. Gemini TTS (optional studio-grade AI voice)
        if config.tts_engine == "gemini":
            api_key = config.resolve_gemini_api_key()
            if api_key:
                voice = resolve_voice("gemini", config.gemini_voice)
                cache_path = self.cache.get_path(
                    "gemini", voice, config.speech_rate, text, GeminiTTSProvider.file_extension
                )
                if self.cache.is_valid(cache_path):
                    return TTSResult(audio_path=cache_path, provider_used="gemini")
                try:
                    GeminiTTSProvider(api_key).synthesize(text, voice, config.speech_rate, cache_path)
                    return TTSResult(audio_path=cache_path, provider_used="gemini")
                except Exception as e:
                    print(f"Gemini TTS fallback warning: {e}")
                    warning = "Gemini TTS indisponível; usando Edge Neural."
            else:
                warning = "Chave Gemini não configurada; usando Edge Neural."

        # 2. Edge Neural TTS (default or fallback from Gemini)
        edge_voice = resolve_voice("edge", config.edge_voice)
        edge_path = self.cache.get_path(
            self._edge.name, edge_voice, config.speech_rate, text, self._edge.file_extension
        )
        if self.cache.is_valid(edge_path):
            return TTSResult(audio_path=edge_path, provider_used="edge", warning=warning)

        try:
            self._edge.synthesize(text, edge_voice, config.speech_rate, edge_path)
            return TTSResult(audio_path=edge_path, provider_used="edge", warning=warning)
        except Exception as e:
            print(f"edge-tts fallback warning: {e}")

        # 3. Last-resort fallback: Google Translate TTS
        fallback_path = self.fallback_dir / "temp_speech_fallback.mp3"
        self._gtts.synthesize(text, "en", config.speech_rate, fallback_path)
        return TTSResult(
            audio_path=fallback_path,
            provider_used="gtts",
            warning="Edge TTS falhou; usando voz básica (fallback).",
        )
