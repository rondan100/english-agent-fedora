from __future__ import annotations

import json
import random
from pathlib import Path

from tech_english.config import PHRASES_PATH
from .models import Phrase

DEFAULT_FALLBACK_PHRASE = Phrase(
    id=1,
    category="Architecture",
    english="We implemented API-led connectivity across all microservices.",
    translation="Implementamos conectividade orientada a API em todos os microsserviços.",
    tip="Use 'API-led connectivity' para entrevistas MuleSoft.",
)


class PhraseRepository:
    """Manages phrase persistence (phrases.json) and the shuffled study queue."""

    def __init__(self, phrases_path: Path = PHRASES_PATH):
        self.phrases_path = phrases_path
        self.phrases: list[Phrase] = []
        self._queue: list[Phrase] = []
        self.load()

    def load(self) -> list[Phrase]:
        loaded: list[Phrase] = []
        if self.phrases_path.exists():
            try:
                raw_items = json.loads(self.phrases_path.read_text(encoding="utf-8"))
                loaded = [Phrase.from_dict(item) for item in raw_items]
            except Exception:
                loaded = []

        self.phrases = loaded or [DEFAULT_FALLBACK_PHRASE]
        self._refill_queue()
        return self.phrases

    def _refill_queue(self) -> None:
        self._queue = list(self.phrases)
        random.shuffle(self._queue)

    def next_phrase(self) -> Phrase:
        if not self._queue:
            self._refill_queue()
        return self._queue.pop(0)

    def requeue(self, phrase: Phrase) -> None:
        self._queue.append(phrase)

    def add_phrase(self, category: str, english: str, translation: str, tip: str) -> Phrase:
        next_id = max((p.id for p in self.phrases), default=0) + 1
        new_phrase = Phrase(
            id=next_id,
            category=category,
            english=english,
            translation=translation,
            tip=tip,
        )
        self.phrases.append(new_phrase)
        self._save()
        self._queue.append(new_phrase)
        return new_phrase

    def _save(self) -> None:
        payload = [p.to_dict() for p in self.phrases]
        self.phrases_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
