"""Konuşmadan isim çözümleme (v0.3): SPEAKER_01 → "Berat".

Kural tabanlıdır; ek model indirmez, CPU'da anında çalışır. Üç tür ipucu
toplar ve her (konuşmacı, isim) çifti için puan hesaplar:

1. Hitap — "Berat günaydın", "Okan Bey", "Ayşe Hanım, ...", "sağ ol Burak":
   * Hitap eden kişi o isim DEĞİLDİR (kimse kendine adıyla seslenmez): -3
   * Hemen ardından (birkaç saniye içinde) cevap veren farklı kişi büyük
     ihtimalle o isimdir: +2
2. Kendini tanıtma — "Ben Okan", "benim adım Ayşe", "adım Burak": +5
3. Kullanıcının elle verdiği eşleşme (--assign SPEAKER_02=Burak): kesin.

Sonra en yüksek puanlı çiftlerden başlayarak her konuşmacıya en fazla bir,
her isme en fazla bir eşleşme yapılır. Puanı pozitif olmayan hiçbir şey
atanmaz: yanlış isim vermektense "SPEAKER_01" bırakmak daha iyidir.

Not: "Onu sana Metin halinde döksün" gibi cümlelerde "Metin" bir isim gibi
görünür ama hitap kalıbında olmadığı için ipucu sayılmaz.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .segment import Segment

W_NOT_SELF = -3.0
W_RESPONDER = 2.0
W_INTRO = 5.0
RESPONSE_WINDOW = 4.0  # sn: konuşmacı değişiminde kabul edilen en uzun sessizlik
RESPONSE_MAX_DELAY = 10.0  # sn: hitaptan sonra cevabın başlayabileceği en geç an

TITLES = {
    "bey", "beyefendi", "hanım", "hanımefendi", "hoca", "hocam", "abi", "abim",
    "abla", "ablam", "kardeşim", "reis", "usta", "efendi",
}
GREETINGS = {
    "günaydın", "merhaba", "merhabalar", "selam", "selamlar", "iyi akşamlar",
    "iyi günler", "hoş geldin", "hoş geldiniz", "nasılsın", "nasılsınız",
    "teşekkürler", "teşekkür ederim", "sağ ol", "sağol", "sağ olun",
    "eyvallah", "kolay gelsin", "geçmiş olsun",
}
INTRO_PREFIXES = [("benim", "adım"), ("benim", "ismim"), ("adım",), ("ismim",), ("ben",)]

# Büyük harfle başlasa da isim olmayan sık kelimeler
STOPWORDS = {
    "tamam", "evet", "hayır", "yok", "var", "bak", "ben", "sen", "o", "biz", "siz",
    "onlar", "bu", "şu", "valla", "vallahi", "yani", "ama", "ve", "de", "da", "he",
    "hı", "eh", "şimdi", "mesela", "peki", "olsun", "hadi", "lütfen", "abi", "abla",
    "hocam", "kardeşim", "arkadaşlar", "günaydın", "merhaba", "selam", "neyse",
    "aynen", "işte", "şey", "ne", "niye", "neden", "nasıl", "ayrıca", "fakat",
    "ya", "değil", "inşallah", "maşallah", "allah", "amin", "cidden", "gerçekten",
}

# Küçük harfle yazılmış isimleri de yakalamak için yaygın Türkçe isimler
COMMON_NAMES = {
    "ahmet", "mehmet", "mustafa", "ali", "hüseyin", "hasan", "ibrahim", "ismail",
    "osman", "yusuf", "murat", "ömer", "ramazan", "halil", "süleyman", "abdullah",
    "mahmut", "recep", "salih", "fatih", "kadir", "emre", "burak", "berat", "okan",
    "can", "cem", "kemal", "kerem", "mert", "onur", "serkan", "volkan", "tolga",
    "hakan", "cihan", "eren", "enes", "furkan", "yasin", "yunus", "emir", "efe",
    "arda", "baran", "berk", "batuhan", "oğuz", "uğur", "umut", "sinan", "gökhan",
    "erkan", "erdem", "deniz", "barış", "tuncay", "levent", "orhan", "selim",
    "metin", "kaan", "alp", "ozan", "taha", "talha", "mertcan", "doğan", "serdar",
    "ayşe", "fatma", "emine", "hatice", "zeynep", "elif", "meryem", "şerife",
    "zehra", "sultan", "hanife", "merve", "büşra", "esra", "özlem", "yasemin",
    "derya", "ebru", "gamze", "gizem", "selin", "ece", "ezgi", "irem", "kübra",
    "melis", "nur", "seda", "sibel", "tuğba", "pınar", "aslı", "buse", "damla",
    "dilara", "ela", "eylül", "defne", "ceren", "cansu", "sena", "simge", "beyza",
}

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)

# Sen/siz'e konuşulduğunu gösteren kelimeler: "Okan Bey ne dersiniz?"
SECOND_PERSON_WORDS = {"sen", "siz", "sana", "size", "seni", "sizi", "senin", "sizin"}
# Fiilde 2. çoğul / soru eki: dersiniz, geldiniz, bakar mısınız, misin
_SECOND_PERSON_VERB = re.compile(r"(sınız|siniz|sunuz|sünüz|mısın|misin|musun|müsün)$")


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_title(s: str) -> str:
    s = tr_lower(s)
    if not s:
        return s
    first = {"i": "İ", "ı": "I"}.get(s[0], s[0].upper())
    return first + s[1:]


@dataclass
class Token:
    text: str
    lower: str
    start: int  # metindeki karakter konumu
    end: int


@dataclass
class Evidence:
    kind: str  # "hitap" | "cevap" | "tanıtma" | "elle"
    speaker: str
    name: str
    weight: float
    time: float
    text: str

    def to_dict(self) -> dict:
        return {
            "tür": self.kind, "konuşmacı": self.speaker, "isim": self.name,
            "puan": self.weight, "zaman": round(self.time, 2), "cümle": self.text,
        }


@dataclass
class NameResult:
    mapping: Dict[str, str] = field(default_factory=dict)  # SPEAKER_01 -> Berat
    scores: Dict[Tuple[str, str], float] = field(default_factory=dict)
    evidence: List[Evidence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "eşleşmeler": self.mapping,
            "puanlar": {f"{s}|{n}": v for (s, n), v in sorted(self.scores.items())},
            "ipuçları": [e.to_dict() for e in self.evidence],
        }


class NameFinder:
    def __init__(self, names: Optional[Iterable[str]] = None):
        # Kullanıcı katılımcı listesi verdiyse sadece o isimler aranır
        self.user_names = {tr_lower(n.strip()): n.strip() for n in (names or []) if n.strip()}

    # --- isim adayı mı? -------------------------------------------------
    def canonical(self, tok: Token) -> Optional[str]:
        if self.user_names:
            return self.user_names.get(tok.lower)
        if tok.lower in STOPWORDS or tok.lower in TITLES or len(tok.lower) < 2:
            return None
        if tok.lower in COMMON_NAMES or tok.text[0].isupper():
            return tr_title(tok.text)
        return None

    def known(self, tok: Token) -> bool:
        """Sadece büyük harfe bakmadan, listeden bilinen bir isim mi?"""
        if self.user_names:
            return tok.lower in self.user_names
        return tok.lower in COMMON_NAMES

    # --- metin çözümleme ------------------------------------------------
    @staticmethod
    def tokens(text: str) -> List[Token]:
        return [Token(m.group(), tr_lower(m.group()), m.start(), m.end())
                for m in _WORD.finditer(text)]

    @staticmethod
    def _after(text: str, tok: Token) -> str:
        return text[tok.end:tok.end + 1]

    @staticmethod
    def _phrase(toks: List[Token], i: int, n: int) -> str:
        return " ".join(t.lower for t in toks[i:i + n])

    def _matches_any(self, toks: List[Token], i: int, phrases: Set[str]) -> bool:
        return any(self._phrase(toks, i, n) in phrases for n in (1, 2, 3))

    def _ends_any(self, toks: List[Token], i: int, phrases: Set[str]) -> bool:
        """toks[..i) bir selamlama ile mi bitiyor? (ör. 'sağ ol' + İSİM)"""
        return any(i - n >= 0 and self._phrase(toks, i - n, n) in phrases for n in (1, 2, 3))

    def find_vocatives(self, text: str) -> List[str]:
        """Cümlede doğrudan seslenilen isimler."""
        toks = self.tokens(text)
        found: List[str] = []
        for i, tok in enumerate(toks):
            name = self.canonical(tok)
            if not name:
                continue
            after = self._after(text, tok)
            if after in ("'", "’"):  # "Berat'ın", "Okan'a": hitap değil, bahsetme
                continue
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            is_voc = False
            if nxt is not None and nxt.lower in TITLES and self._after(text, nxt) not in ("'", "’"):
                # "Okan Bey," / "Okan Bey günaydın" / "Okan Bey ne dersiniz?" → hitap
                # "Hüseyin hocam dediği AI" / "Okan Bey de geldi" → bahsetme
                is_voc = self._title_is_vocative(text, toks, i + 1)
            elif nxt is not None and self._matches_any(toks, i + 1, GREETINGS):
                is_voc = True  # Berat günaydın
            elif self._ends_any(toks, i, GREETINGS) and after in ("", ".", "!", "?", ","):
                is_voc = True  # günaydın Berat, sağ ol Burak
            elif self.known(tok) and i == 0 and after == ",":
                is_voc = True  # "Berat, şuna bakar mısın"
            elif self.known(tok) and after in ("?", "!") and i == len(toks) - 1:
                is_voc = True  # "... değil mi Berat?"
            if is_voc and name not in found:
                found.append(name)
        return found

    def _title_is_vocative(self, text: str, toks: List[Token], t: int) -> bool:
        after_title = self._after(text, toks[t])
        if after_title in ("", ",", ".", "!", "?") and (
            after_title != "" or t == len(toks) - 1
        ):
            return True
        if self._matches_any(toks, t + 1, GREETINGS):
            return True
        return any(
            tok.lower in SECOND_PERSON_WORDS or _SECOND_PERSON_VERB.search(tok.lower)
            for tok in toks[t + 1:]
        )

    def find_intros(self, text: str) -> List[str]:
        """'Ben Okan', 'benim adım Ayşe' gibi kendini tanıtmalar."""
        toks = self.tokens(text)
        found: List[str] = []
        for i, tok in enumerate(toks):
            for prefix in INTRO_PREFIXES:
                n = len(prefix)
                if i - n < 0 or tuple(t.lower for t in toks[i - n:i]) != prefix:
                    continue
                name = self.canonical(tok)
                # "ben" çok sık geçtiği için orada sadece bilinen isimlere güven
                if name and (prefix != ("ben",) or self.known(tok)):
                    if self._after(text, tok) not in ("'", "’") and name not in found:
                        found.append(name)
        return found

    # --- ana algoritma --------------------------------------------------
    def resolve(
        self, segments: List[Segment], manual: Optional[Dict[str, str]] = None
    ) -> NameResult:
        res = NameResult()
        segs = [s for s in segments if s.speaker and s.text.strip()]

        def add(kind, spk, name, w, seg):
            res.evidence.append(Evidence(kind, spk, name, w, seg.start, seg.text.strip()))
            res.scores[(spk, name)] = res.scores.get((spk, name), 0.0) + w

        for idx, seg in enumerate(segs):
            for name in self.find_intros(seg.text):
                add("tanıtma", seg.speaker, name, W_INTRO, seg)
            for name in self.find_vocatives(seg.text):
                add("hitap", seg.speaker, name, W_NOT_SELF, seg)
                # Hitap eden konuşmaya devam edebilir ("Berat günaydın. Nasılsın?");
                # ilk farklı konuşmacıyı bul.
                j = idx + 1
                while (j < len(segs) and segs[j].speaker == seg.speaker
                       and segs[j].start - seg.end <= RESPONSE_MAX_DELAY):
                    j += 1
                if (j < len(segs) and segs[j].speaker != seg.speaker
                        and segs[j].start - segs[j - 1].end <= RESPONSE_WINDOW
                        and segs[j].start - seg.end <= RESPONSE_MAX_DELAY):
                    add("cevap", segs[j].speaker, name, W_RESPONDER, segs[j])

        taken_names: Set[str] = set()
        for spk, name in (manual or {}).items():
            res.mapping[spk] = name
            taken_names.add(tr_lower(name))
            res.evidence.append(Evidence("elle", spk, name, float("inf"), 0.0, "--assign"))

        for (spk, name), score in sorted(res.scores.items(), key=lambda kv: -kv[1]):
            if score <= 0:
                break
            if spk in res.mapping or tr_lower(name) in taken_names:
                continue
            res.mapping[spk] = name
            taken_names.add(tr_lower(name))
        return res


# Selama verilen kısa cevaplar ("Günaydın.", "Sana da.", "Teşekkürler.")
REPLY_PHRASES = GREETINGS | {
    "sana da", "size de", "sizlere de", "iyiyim", "iyiyim sağ ol", "aleyküm selam",
    "aleykümselam", "ne demek", "rica ederim", "buyur", "buyurun", "efendim",
}
ECHO_MAX_GAP = 1.5  # sn


def fix_echo_replies(
    segments: List[Segment], finder: "NameFinder", mapping: Dict[str, str]
) -> List[dict]:
    """"Berat günaydın." → (aynı kişi) "Günaydın." durumunu düzeltir.

    pyannote çok kısa cevapları önceki konuşmacıya yazabiliyor. Bir kişinin
    birine adıyla seslendikten hemen sonra kendi kendine aynı selamı vermesi
    pek olası olmadığı için, bu kısa cevap hitap edilen kişiye atanır:
      * O kişinin konuşmacı kimliği biliniyorsa doğrudan ona,
      * bilinmiyorsa "Berat (tahmini)" etiketiyle.
    Değişiklikleri (JSON'a yazmak için) liste olarak döner.
    """
    name_to_id = {tr_lower(v): k for k, v in mapping.items()}
    changes: List[dict] = []
    segs = [s for s in segments if s.speaker and s.text.strip()]
    for prev, seg in zip(segs, segs[1:]):
        prev_id = prev.speaker_id or prev.speaker
        seg_id = seg.speaker_id or seg.speaker
        if prev_id != seg_id or seg.start - prev.end > ECHO_MAX_GAP:
            continue
        reply = " ".join(t.lower for t in finder.tokens(seg.text))
        if reply not in REPLY_PHRASES:
            continue
        targets = [n for n in finder.find_vocatives(prev.text)
                   if tr_lower(n) != tr_lower(mapping.get(prev_id, ""))]
        if len(targets) != 1:
            continue
        name = targets[0]
        target_id = name_to_id.get(tr_lower(name))
        label = mapping[target_id] if target_id else f"{name} (tahmini)"
        changes.append({
            "zaman": round(seg.start, 2), "cümle": seg.text.strip(),
            "eski": seg.speaker, "yeni": label,
        })
        seg.speaker_id = target_id or seg_id
        seg.speaker = label
    return changes


def parse_assignments(items: Iterable[str]) -> Dict[str, str]:
    """['SPEAKER_02=Burak'] -> {'SPEAKER_02': 'Burak'}"""
    out: Dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--assign biçimi SPEAKER_XX=İsim olmalı: {item!r}")
        spk, name = item.split("=", 1)
        out[spk.strip().upper()] = name.strip()
    return out


def apply_names(segments: List[Segment], mapping: Dict[str, str]) -> List[Segment]:
    for s in segments:
        if s.speaker:
            s.speaker_id = s.speaker_id or s.speaker
            s.speaker = mapping.get(s.speaker_id, s.speaker_id)
    return segments


def summary_lines(res: NameResult, speakers: List[str]) -> List[str]:
    """Terminalde gösterilecek kısa özet."""
    lines = []
    for spk in speakers:
        if spk in res.mapping:
            lines.append(f"{spk} → {res.mapping[spk]}")
            continue
        nots = sorted({n for (s, n), v in res.scores.items() if s == spk and v < 0})
        extra = f" ({', '.join(nots)} değil)" if nots else ""
        lines.append(f"{spk} → belirlenemedi{extra}")
    return lines
