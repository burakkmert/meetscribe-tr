import pytest

from meetscribe.cli import build_parser, main, next_run_dir


def test_defaults():
    args = build_parser().parse_args(["a.mp3"])
    assert args.formats == ["txt", "srt"]
    assert args.language == "tr"
    assert args.model == "large-v3-turbo"


def test_missing_file_returns_error(tmp_path):
    assert main([str(tmp_path / "yok.mp3")]) == 2


def test_invalid_format():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["a.mp3", "-f", "docx"])


def test_next_run_dir(tmp_path):
    base = tmp_path / "outputs"
    assert next_run_dir(base).name == "test01"  # klasör henüz yok
    (base / "test01").mkdir(parents=True)
    (base / "test07").mkdir()
    (base / "testler").mkdir()  # sayı değil, sayılmamalı
    assert next_run_dir(base).name == "test08"


def test_json_input_reprocess_names(tmp_path):
    import json

    src = tmp_path / "kayit.json"
    src.write_text(json.dumps({"metadata": {}, "segments": [
        {"start": 0, "end": 1, "speaker": "SPEAKER_00", "text": "Berat günaydın."},
        {"start": 1.2, "end": 1.8, "speaker": "SPEAKER_01", "text": "Günaydın."},
    ]}), encoding="utf-8")
    out = tmp_path / "out"
    assert main([str(src), "-o", str(out), "-f", "txt", "json",
                 "--assign", "SPEAKER_00=Burak"]) == 0
    txt = (out / "test01" / "kayit.txt").read_text(encoding="utf-8")
    assert txt == "Burak: Berat günaydın.\n\nBerat: Günaydın.\n"
    data = json.loads((out / "test01" / "kayit.json").read_text(encoding="utf-8"))
    assert data["segments"][1]["speaker_id"] == "SPEAKER_01"
    assert data["metadata"]["names"]["eşleşmeler"] == {"SPEAKER_00": "Burak", "SPEAKER_01": "Berat"}

    # Çıktı JSON'u tekrar işlenebilmeli (isimler orijinal kimliğe döner)
    assert main([str(out / "test01" / "kayit.json"), "-o", str(out), "--no-names",
                 "-f", "txt"]) == 0
    assert (out / "test02" / "kayit.txt").read_text(encoding="utf-8").startswith("SPEAKER_00:")


def test_settings_saved_in_json(tmp_path, monkeypatch):
    """Model yüklemeden: transcriber modülünü sahtesiyle değiştir."""
    import json
    import sys
    import types

    from meetscribe.segment import Segment

    fake = types.ModuleType("meetscribe.transcriber")

    class TranscribeConfig:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class Transcriber:
        device, compute_type = "cpu", "int8"

        def __init__(self, cfg):
            pass

        def transcribe(self, audio, on_progress=None, source=None):
            return [Segment(0, 1, "Merhaba")], {"duration": 1.0}

    fake.TranscribeConfig, fake.Transcriber = TranscribeConfig, Transcriber
    fake.load_audio = lambda p: None
    fake.print_progress = lambda *a: None
    monkeypatch.setitem(sys.modules, "meetscribe.transcriber", fake)

    media = tmp_path / "kayit.mp4"
    media.write_bytes(b"")
    out = tmp_path / "out"
    assert main([str(media), "-o", str(out), "-f", "json", "--prompt", "X, Y"]) == 0
    meta = json.loads((out / "test01" / "kayit.json").read_text(encoding="utf-8"))["metadata"]
    assert meta["settings"]["prompt"] == "X, Y"
    assert meta["settings"]["condition_on_previous_text"] is False
    assert meta["settings"]["diarize"] is False
