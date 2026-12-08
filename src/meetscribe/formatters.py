"""Segment listesini farklı çıktı formatlarına çevirir."""

import json
from typing import Callable, Dict, List

from .segment import Segment


def _split_time(seconds: float):
    total_ms = int(round(max(seconds, 0.0) * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return hours, minutes, secs, ms


def srt_timestamp(seconds: float) -> str:
    h, m, s, ms = _split_time(seconds)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def vtt_timestamp(seconds: float) -> str:
    h, m, s, ms = _split_time(seconds)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _label(seg: Segment) -> str:
    return f"{seg.speaker}: " if seg.speaker else ""


def to_txt(segments: List[Segment]) -> str:
    segs = [s for s in segments if s.text.strip()]
    if not any(s.speaker for s in segs):
        return "\n".join(s.text.strip() for s in segs) + "\n"

    # Konuşmacı varsa: aynı kişinin ardışık cümlelerini tek paragrafta birleştir,
    # böylece metin bir röportaj dökümü gibi okunur.
    lines: List[str] = []
    current = None
    for s in segs:
        if s.speaker == current and lines:
            lines[-1] += " " + s.text.strip()
        else:
            lines.append(f"{_label(s)}{s.text.strip()}")
            current = s.speaker
    return "\n\n".join(lines) + "\n"


def to_srt(segments: List[Segment]) -> str:
    blocks = []
    for i, s in enumerate((s for s in segments if s.text.strip()), start=1):
        blocks.append(
            f"{i}\n{srt_timestamp(s.start)} --> {srt_timestamp(s.end)}\n"
            f"{_label(s)}{s.text.strip()}\n"
        )
    return "\n".join(blocks)


def to_vtt(segments: List[Segment]) -> str:
    blocks = ["WEBVTT\n"]
    for s in segments:
        if not s.text.strip():
            continue
        blocks.append(
            f"{vtt_timestamp(s.start)} --> {vtt_timestamp(s.end)}\n"
            f"{_label(s)}{s.text.strip()}\n"
        )
    return "\n".join(blocks)


def to_json(segments: List[Segment], metadata: Dict = None) -> str:
    payload = {
        "metadata": metadata or {},
        "segments": [s.to_dict() for s in segments],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


FORMATTERS: Dict[str, Callable] = {
    "txt": to_txt,
    "srt": to_srt,
    "vtt": to_vtt,
    "json": to_json,
}
