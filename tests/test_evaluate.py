import json

from meetscribe.evaluate import align, main, normalize, read_transcript, score


def test_normalize_turkish_and_labels():
    assert normalize("SPEAKER_00: Adam Whisper'ı BEDAVA yapacak, ya!") == [
        "adam", "whisperı", "bedava", "yapacak", "ya",
    ]
    assert normalize("Berat (tahmini): İYİ Işık") == ["iyi", "ışık"]


def test_align_ops():
    a = align("a b c d".split(), "a x c d e".split())
    assert [k for k, _, _ in a.ops] == ["ok", "sub", "ok", "ok", "ins"]
    a = align("a b c".split(), "a c".split())
    assert [k for k, _, _ in a.ops] == ["ok", "del", "ok"]


def test_score_real_example():
    ref = "Adam Whisper'ı bedava yapacak ya. A planı da boştur."
    hyp = "Adam bisperi bedava yapacak ya. Al planı da boştur."
    s = score(ref, hyp)
    assert (s.sub, s.dele, s.ins) == (2, 0, 0)
    assert round(s.wer, 3) == round(2 / 9, 3)
    assert 0 < s.cer < s.wer
    assert score(ref, ref).wer == 0


def test_read_srt_and_json(tmp_path):
    srt = tmp_path / "k.srt"
    srt.write_text("1\n00:00:00,400 --> 00:00:02,300\nSPEAKER_00: Olsun.\n\n"
                   "2\n00:00:02,760 --> 00:00:04,540\nBurak: Bak.\n", encoding="utf-8")
    assert normalize(read_transcript(srt)) == ["olsun", "bak"]
    js = tmp_path / "k.json"
    js.write_text(json.dumps({"segments": [{"text": "Olsun."}, {"text": "Bak."}]}),
                  encoding="utf-8")
    assert normalize(read_transcript(js)) == ["olsun", "bak"]


def test_cli_compare(tmp_path, capsys):
    ref = tmp_path / "ref.txt"
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    ref.write_text("Berat günaydın", encoding="utf-8")
    a.write_text("SPEAKER_00: berat günaydın", encoding="utf-8")
    b.write_text("SPEAKER_00: berat gün aydın", encoding="utf-8")
    assert main([str(ref), str(a), str(b)]) == 0
    out = capsys.readouterr().out
    assert "WER: %0.0" in out and "Özet" in out
    assert out.index(str(a), out.index("Özet")) < out.index(str(b), out.index("Özet"))


def test_loose_and_acronyms():
    assert normalize("Hüseyin hocanın dediği AI") == ["hüseyin", "hocanın", "dediği", "ai"]
    assert normalize("burda yapacam, biliyo musun, yakıyolar", loose=True) == [
        "burada", "yapacağım", "biliyor", "musun", "yakıyorlar",
    ]
    assert score("yapacam", "yapacağım").wer == 1
    assert score("yapacam", "yapacağım", loose=True).wer == 0
