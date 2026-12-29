from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from tech_english.config import AUDIO_CACHE_DIR


@dataclass
class TTSResult:
    audio_path: Path
    provider_used: str
    warning: str | None = None


class TTSProvider(ABC):
    """Strategy interface for Text-to-Speech providers."""

    name: str
    file_extension: str

    @abstractmethod
    def synthesize(self, text: str, voice: str, rate: str, output_path: Path) -> None:
        """Generate an audio file at output_path."""


class AudioCache:
    """Disk cache for synthesized audio files keyed by provider, voice, rate, and text."""

    def __init__(self, cache_dir: Path = AUDIO_CACHE_DIR):
        self.cache_dir = cache_dir

    def get_path(self, provider: str, voice: str, rate: str, text: str, extension: str) -> Path:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(f"{provider}|{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:24]
        ext = extension.lstrip(".")
        return self.cache_dir / f"{provider}_{digest}.{ext}"

    def is_valid(self, path: Path) -> bool:
        return path.exists() and path.stat().st_size > 1000

    def count(self) -> int:
        if not self.cache_dir.exists():
            return 0
        return sum(1 for f in self.cache_dir.glob("*.*") if f.is_file())

    def clear(self) -> int:
        removed = 0
        if not self.cache_dir.exists():
            return 0
        for f in self.cache_dir.glob("*.*"):
            try:
                f.unlink()
                removed += 1
            except OSError:
                pass
        return removed
