from meetscribe.names import (
    NameFinder, apply_names, fix_echo_replies, parse_assignments, tr_title,
)
from meetscribe.segment import Segment

F = NameFinder()


def test_vocatives():
    assert F.find_vocatives("Berat günaydın.") == ["Berat"]
    assert F.find_vocatives("berat günaydın") == ["Berat"]  # küçük harf, bilinen isim
    assert F.find_vocatives("Günaydın Okan.") == ["Okan"]
    assert F.find_vocatives("Sağ ol Burak.") == ["Burak"]
    assert F.find_vocatives("Okan Bey, raporu gördünüz mü?") == ["Okan"]
    assert F.find_vocatives("Ayşe Hanım ne dersiniz?") == ["Ayşe"]
    assert F.find_vocatives("Berat, şuna bakar mısın?") == ["Berat"]
    assert F.find_vocatives("Bunu yaptın mı Berat?") == ["Berat"]


def test_mentions_are_not_vocatives():
    # Gerçek kayıttan: Hüseyin hocadan bahsediliyor, ona seslenilmiyor
    assert F.find_vocatives("Hüseyin hocam dediği AI var ya.") == []
    assert F.find_vocatives("Okan Bey de toplantıya geldi.") == []
    assert F.find_vocatives("Berat'ın dediği doğru.") == []
    assert F.find_vocatives("Okan Bey'e söyledim.") == []
    # "Metin" bir isim ama burada "metin" anlamında
    assert F.find_vocatives("Onu sana Metin halinde döksün.") == []
    # Büyük harfli ama isim olmayan kelimeler
    assert F.find_vocatives("Bak, demişsem şerefsizim.") == []
    assert F.find_vocatives("Tamam günaydın.") == []


def test_intros():
    assert F.find_intros("Merhaba, ben Okan.") == ["Okan"]
    assert F.find_intros("Benim adım Ayşe Yılmaz.") == ["Ayşe"]
    assert F.find_intros("Ben ses kaydı açtım.") == []
    assert F.find_intros("Ben Diyarbakırlıyım.") == []  # "ben"den sonra sadece bilinen isim


def test_user_name_list_restricts():
    f = NameFinder(["Zerdüş"])
    assert f.find_vocatives("Zerdüş günaydın.") == ["Zerdüş"]
    assert f.find_vocatives("Berat günaydın.") == []  # listede yok


def _segs(*rows):
    return [Segment(a, b, t, speaker=s) for a, b, s, t in rows]


def test_resolve_responder_and_not_self():
    segs = _segs(
        (0, 1, "SPEAKER_00", "Berat günaydın."),
        (1.2, 1.8, "SPEAKER_01", "Günaydın."),
    )
    res = F.resolve(segs)
    assert res.mapping == {"SPEAKER_01": "Berat"}
    assert res.scores[("SPEAKER_00", "Berat")] < 0


def test_resolve_responder_after_same_speaker_continues():
    segs = _segs(
        (0, 1, "SPEAKER_00", "Okan Bey günaydın."),
        (1.1, 2.5, "SPEAKER_00", "Raporu getirdiniz mi?"),
        (3.0, 4.0, "SPEAKER_01", "Evet getirdim."),
    )
    assert F.resolve(segs).mapping == {"SPEAKER_01": "Okan"}


def test_resolve_real_recording_ending():
    # Gerçek testte pyannote Berat'ın kısa cevabını ayıramamıştı: hepsi SPEAKER_02
    segs = _segs(
        (24.26, 26.22, "SPEAKER_02", "Hüseyin hocam dediği AI var ya."),
        (29.62, 29.76, "SPEAKER_01", "Tamam."),
        (114.29, 115.19, "SPEAKER_02", "Berat günaydın."),
        (115.25, 115.73, "SPEAKER_02", "Günaydın."),
    )
    res = F.resolve(segs)
    assert res.mapping == {}  # yanlış isim vermektense boş bırak
    assert res.scores[("SPEAKER_02", "Berat")] < 0


def test_intro_beats_and_manual_override():
    segs = _segs(
        (0, 2, "SPEAKER_00", "Merhaba, ben Okan."),
        (2.5, 3, "SPEAKER_01", "Hoş geldin Okan."),
    )
    res = F.resolve(segs, manual={"SPEAKER_01": "Burak"})
    assert res.mapping == {"SPEAKER_00": "Okan", "SPEAKER_01": "Burak"}


def test_one_name_per_speaker():
    segs = _segs(
        (0, 1, "SPEAKER_00", "Ben Okan."),
        (2, 3, "SPEAKER_01", "Ben Okan."),  # ikinci kişi aynı ismi alamaz
    )
    assert len(F.resolve(segs).mapping) == 1


def test_apply_names_and_helpers():
    segs = _segs((0, 1, "SPEAKER_01", "Günaydın."))
    apply_names(segs, {"SPEAKER_01": "Berat"})
    assert segs[0].speaker == "Berat" and segs[0].speaker_id == "SPEAKER_01"
    assert segs[0].to_dict()["speaker_id"] == "SPEAKER_01"
    assert parse_assignments(["speaker_02=Burak"]) == {"SPEAKER_02": "Burak"}
    assert tr_title("İREM") == "İrem" and tr_title("ışık") == "Işık"


def _real_ending():
    # Gerçek kaydın sonu: pyannote Berat'ın cevaplarını Burak'a (SPEAKER_02) yazmıştı
    return _segs(
        (111.29, 112.43, "SPEAKER_02", "Mesela ben sana Berat günaydın diyeceğim."),
        (112.65, 113.69, "SPEAKER_02", "Sen de günaydın de."),
        (114.29, 115.19, "SPEAKER_02", "Berat günaydın."),
        (115.25, 115.73, "SPEAKER_02", "Günaydın."),
        (115.83, 116.21, "SPEAKER_02", "Tamam."),
        (117.47, 117.95, "SPEAKER_02", "Günaydın."),
    )


def test_echo_fix_unknown_target():
    segs = _real_ending()
    apply_names(segs, {"SPEAKER_02": "Burak"})
    changes = fix_echo_replies(segs, F, {"SPEAKER_02": "Burak"})
    assert [s.speaker for s in segs] == [
        "Burak", "Burak", "Burak", "Berat (tahmini)", "Burak", "Burak",
    ]
    assert changes == [{"zaman": 115.25, "cümle": "Günaydın.",
                        "eski": "Burak", "yeni": "Berat (tahmini)"}]


def test_echo_fix_known_target_uses_real_label():
    segs = _segs(
        (0, 1, "SPEAKER_00", "Okan Bey günaydın."),
        (1.05, 1.4, "SPEAKER_00", "Günaydın."),
        (2, 3, "SPEAKER_01", "Rapor hazır."),
    )
    mapping = {"SPEAKER_00": "Burak", "SPEAKER_01": "Okan"}
    apply_names(segs, mapping)
    fix_echo_replies(segs, F, mapping)
    assert segs[1].speaker == "Okan" and segs[1].speaker_id == "SPEAKER_01"


def test_echo_fix_leaves_normal_speech_alone():
    segs = _segs(
        (0, 1, "SPEAKER_00", "Berat günaydın."),
        (1.1, 2.5, "SPEAKER_00", "Günaydın arkadaşlar, başlayalım."),  # cevap değil
        (5.0, 5.5, "SPEAKER_00", "Günaydın."),  # çok geç
    )
    assert fix_echo_replies(segs, F, {}) == []
