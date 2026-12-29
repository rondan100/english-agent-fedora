from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Phrase:
    id: int
    category: str
    english: str
    translation: str
    tip: str

    @classmethod
    def from_dict(cls, data: dict) -> Phrase:
        return cls(
            id=int(data.get("id", 0)),
            category=str(data.get("category", "Technical English")),
            english=str(data.get("english", "")),
            translation=str(data.get("translation", "")),
            tip=str(data.get("tip", "")),
        )

    def to_dict(self) -> dict:
        return asdict(self)
