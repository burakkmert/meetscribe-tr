from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Word:
    start: float
    end: float
    text: str  # Whisper kelimeyi baştaki boşlukla verir: " günaydın"


@dataclass
class Segment:
    """Zaman damgalı tek bir konuşma parçası."""

    start: float  # saniye
    end: float  # saniye
    text: str
    speaker: Optional[str] = None  # diarization (v0.2) ile doldurulur
    words: List[Word] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "speaker": self.speaker,
            "text": self.text.strip(),
        }


@dataclass
class SpeakerTurn:
    """Diarization çıktısı: [start, end) aralığında `speaker` konuşuyor."""

    start: float
    end: float
    speaker: str
