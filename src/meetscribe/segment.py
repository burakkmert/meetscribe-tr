from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class Segment:
    """Zaman damgalı tek bir konuşma parçası."""

    start: float  # saniye
    end: float  # saniye
    text: str
    speaker: Optional[str] = None  # v0.2'de diarization ile doldurulacak

    def to_dict(self) -> dict:
        return asdict(self)
