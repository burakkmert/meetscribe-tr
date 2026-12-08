import json

from meetscribe.formatters import srt_timestamp, to_json, to_srt, to_txt, to_vtt, vtt_timestamp
from meetscribe.segment import Segment

SEGS = [
    Segment(0.0, 2.5, " Okan Bey günaydın."),
    Segment(2.5, 4.123, " Günaydın, başlayalım mı?"),
    Segment(4.2, 4.5, "   "),  # boş segment atlanmalı
]


def test_timestamps():
    assert srt_timestamp(0) == "00:00:00,000"
    assert srt_timestamp(3661.5) == "01:01:01,500"
    assert vtt_timestamp(59.9996) == "00:01:00.000"  # yuvarlama taşması
    assert srt_timestamp(-1) == "00:00:00,000"


def test_txt():
    assert to_txt(SEGS) == "Okan Bey günaydın.\nGünaydın, başlayalım mı?\n"


def test_txt_with_speaker():
    segs = [Segment(0, 1, "Merhaba", speaker="SPEAKER_00")]
    assert to_txt(segs) == "SPEAKER_00: Merhaba\n"


def test_srt():
    out = to_srt(SEGS)
    assert out.startswith("1\n00:00:00,000 --> 00:00:02,500\nOkan Bey günaydın.\n")
    assert "2\n00:00:02,500 --> 00:00:04,123\n" in out
    assert out.count(" --> ") == 2  # boş segment atlandı


def test_vtt():
    out = to_vtt(SEGS)
    assert out.startswith("WEBVTT\n")
    assert "00:00:02.500 --> 00:00:04.123" in out


def test_json_keeps_turkish_chars():
    out = to_json(SEGS, {"model": "test"})
    assert "günaydın" in out
    data = json.loads(out)
    assert data["metadata"]["model"] == "test"
    assert len(data["segments"]) == 3
