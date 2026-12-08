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
