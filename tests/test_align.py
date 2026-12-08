from meetscribe.align import assign_speakers, speaker_for_span
from meetscribe.formatters import to_srt, to_txt
from meetscribe.segment import Segment, SpeakerTurn, Word

# pyannote etiketleri bilerek ters: önce SPEAKER_01 konuşuyor
TURNS = [
    SpeakerTurn(0.0, 2.0, "SPEAKER_01"),
    SpeakerTurn(2.2, 4.0, "SPEAKER_00"),
]


def test_speaker_for_span_overlap_and_nearest():
    assert speaker_for_span(0.5, 1.5, TURNS) == "SPEAKER_01"
    assert speaker_for_span(1.8, 3.5, TURNS) == "SPEAKER_00"  # çoğunluk
    assert speaker_for_span(2.12, 2.18, TURNS) == "SPEAKER_00"  # boşluk: en yakın
    assert speaker_for_span(0, 1, []) is None


def test_segment_split_on_speaker_change():
    # Whisper "Berat günaydın. Günaydın." diye TEK segment vermiş, ama iki kişi
    seg = Segment(0.0, 3.5, " Berat günaydın. Günaydın.", words=[
        Word(0.0, 0.6, " Berat"),
        Word(0.6, 1.5, " günaydın."),
        Word(2.5, 3.5, " Günaydın."),
    ])
    out = assign_speakers([seg], TURNS)
    assert [(s.speaker, s.text) for s in out] == [
        ("SPEAKER_00", "Berat günaydın."),  # ilk konuşan 00 olarak yeniden adlandırıldı
        ("SPEAKER_01", "Günaydın."),
    ]
    assert out[1].start == 2.5


def test_segment_level_fallback_without_words():
    segs = [Segment(0.0, 1.9, "Merhaba"), Segment(2.3, 3.9, "Selam")]
    out = assign_speakers(segs, TURNS)
    assert [s.speaker for s in out] == ["SPEAKER_00", "SPEAKER_01"]


def test_no_turns_keeps_segments():
    segs = [Segment(0, 1, "Merhaba")]
    assert assign_speakers(segs, [])[0].speaker is None


def test_txt_merges_consecutive_speaker_lines():
    segs = [
        Segment(0, 1, "Merhaba.", speaker="SPEAKER_00"),
        Segment(1, 2, "Nasılsın?", speaker="SPEAKER_00"),
        Segment(2, 3, "İyiyim.", speaker="SPEAKER_01"),
    ]
    assert to_txt(segs) == "SPEAKER_00: Merhaba. Nasılsın?\n\nSPEAKER_01: İyiyim.\n"
    assert "SPEAKER_01: İyiyim." in to_srt(segs)


def test_no_split_inside_sentence():
    # Gerçek testte görülen hata: "Ben ses | kaydı açtım" ortadan bölünüyordu.
    # Diarization sınırı cümlenin ortasına düşse de cümle tek kişiye gitmeli.
    seg = Segment(1.0, 3.0, " Ben ses kaydı açtım.", words=[
        Word(1.0, 1.3, " Ben"),
        Word(1.3, 1.9, " ses"),
        Word(2.1, 2.6, " kaydı"),
        Word(2.6, 3.0, " açtım."),
    ])
    turns = [SpeakerTurn(0.0, 1.95, "A"), SpeakerTurn(1.95, 4.0, "B")]
    out = assign_speakers([seg], turns)
    assert len(out) == 1
    assert out[0].text == "Ben ses kaydı açtım."


def test_turns_renamed_like_segments():
    turns = [SpeakerTurn(0.0, 2.0, "X"), SpeakerTurn(2.0, 4.0, "Y"), SpeakerTurn(5, 6, "Z")]
    assign_speakers([Segment(0, 1.5, "Merhaba"), Segment(2.5, 3.5, "Selam")], turns)
    assert [t.speaker for t in turns] == ["SPEAKER_00", "SPEAKER_01", "SPEAKER_02"]
