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
    speaker: Optional[str] = None  # diarization (v0.2) / isim (v0.3) etiketi
    words: List[Word] = field(default_factory=list)
    speaker_id: Optional[str] = None  # isim atanınca orijinal SPEAKER_XX burada kalır

    def to_dict(self) -> dict:
        d = {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "speaker": self.speaker,
            "text": self.text.strip(),
        }
        if self.speaker_id:
            d["speaker_id"] = self.speaker_id
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Segment":
        return cls(
            start=float(d["start"]), end=float(d["end"]), text=d.get("text", ""),
            # Önceki çalıştırmada isim atandıysa orijinal kimliğe dön
            speaker=d.get("speaker_id") or d.get("speaker"),
        )


@dataclass
class SpeakerTurn:
    """Diarization çıktısı: [start, end) aralığında `speaker` konuşuyor."""

    start: float
    end: float
    speaker: str
