"""Transkript (kim ne dedi?) ile diarization (kim ne zaman konuştu?) birleştirme.

Mantık:
1. Whisper segmenti kelimelerden cümlelere ayrılır (. ? ! … ile biten kelime).
2. Her cümleye, zaman aralığı en çok örtüşen konuşmacı atanır. Hiç örtüşme
   yoksa (konuşmacı geçişindeki boşluklar) en yakın konuşmacı seçilir.
   Konuşmacı değişimine yalnızca cümle sınırında izin verilir; kelime kelime
   atama, sınırdaki zaman kaymaları yüzünden "Ben ses | kaydı açtım" gibi
   cümleyi ortadan bölüyordu.
3. Ardışık aynı konuşmacıya ait cümleler tekrar birleştirilir. Böylece
   Whisper'ın tek segmentte birleştirdiği "Berat günaydın. Günaydın." gibi
   iki kişilik konuşmalar doğru bölünür.
4. Konuşmacılar ilk konuştukları sıraya göre SPEAKER_00, SPEAKER_01... diye
   yeniden adlandırılır (pyannote'un etiket sırası rastgele olabilir).
"""

from typing import Dict, List

from .segment import Segment, SpeakerTurn, Word


def _overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def speaker_for_span(start: float, end: float, turns: List[SpeakerTurn]) -> str:
    """[start, end) aralığı için en uygun konuşmacı."""
    if not turns:
        return None
    totals: Dict[str, float] = {}
    for t in turns:
        ov = _overlap(start, end, t.start, t.end)
        if ov > 0:
            totals[t.speaker] = totals.get(t.speaker, 0.0) + ov
    if totals:
        return max(totals, key=totals.get)
    mid = (start + end) / 2
    nearest = min(turns, key=lambda t: min(abs(mid - t.start), abs(mid - t.end)))
    return nearest.speaker


SENTENCE_END = (".", "?", "!", "…")


def _sentences(words: List[Word]) -> List[List[Word]]:
    out: List[List[Word]] = [[]]
    for w in words:
        out[-1].append(w)
        if w.text.strip().endswith(SENTENCE_END):
            out.append([])
    return [s for s in out if s]


def _split_by_words(seg: Segment, turns: List[SpeakerTurn]) -> List[Segment]:
    groups: List[List[Word]] = []
    speakers: List[str] = []
    for sent in _sentences(seg.words):
        spk = speaker_for_span(sent[0].start, sent[-1].end, turns)
        if speakers and speakers[-1] == spk:
            groups[-1].extend(sent)
        else:
            groups.append(list(sent))
            speakers.append(spk)
    return [
        Segment(
            start=g[0].start,
            end=g[-1].end,
            text="".join(w.text for w in g).strip(),
            speaker=spk,
            words=g,
        )
        for g, spk in zip(groups, speakers)
    ]


def renumber_speakers(
    segments: List[Segment], turns: List[SpeakerTurn] = ()
) -> List[Segment]:
    """Konuşmacıları ilk konuşma sırasına göre yeniden adlandırır.

    turns da aynı adlarla güncellenir (JSON'daki ham diarization çıktısı
    transkriptle aynı etiketleri kullansın diye).
    """
    mapping: Dict[str, str] = {}
    for spk in [s.speaker for s in segments] + [t.speaker for t in turns]:
        if spk is not None and spk not in mapping:
            mapping[spk] = f"SPEAKER_{len(mapping):02d}"
    for s in segments:
        if s.speaker is not None:
            s.speaker = mapping[s.speaker]
    for t in turns:
        t.speaker = mapping[t.speaker]
    return segments


def assign_speakers(segments: List[Segment], turns: List[SpeakerTurn]) -> List[Segment]:
    if not turns:
        return segments
    out: List[Segment] = []
    for seg in segments:
        if seg.words:
            out.extend(_split_by_words(seg, turns))
        else:
            seg.speaker = speaker_for_span(seg.start, seg.end, turns)
            out.append(seg)
    return renumber_speakers(out, turns)
