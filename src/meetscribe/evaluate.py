"""Transkript doğruluğunu ölçer: WER (kelime hata oranı) ve CER (karakter hata oranı).

Ek kütüphane gerektirmez, internetsiz çalışır.

    python -m meetscribe.evaluate referans.txt outputs/test05/kayit.txt
    python -m meetscribe.evaluate referans.txt outputs/test05/kayit.json --show

referans.txt: kaydı dinleyip ELLE yazdığınız doğru metin ("altın standart").
Karşılaştırmadan önce iki metin de normalleştirilir: küçük harf (Türkçe I/İ
kuralıyla), noktalama yok, konuşmacı etiketleri ("SPEAKER_00:", "Burak:")
ve .srt numaraları/zaman damgaları silinir. Yani sadece KELİMELER karşılaştırılır.

WER = (değiştirilen + silinen + eklenen kelime) / referanstaki kelime sayısı
"""

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Sequence, Tuple

_SRT_INDEX = re.compile(r"^\s*\d+\s*$")
_SRT_TIME = re.compile(r"^\s*\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}")
_LABEL = re.compile(r"^\s*[^:\n]{1,40}?:\s+")  # "SPEAKER_00: ", "Berat (tahmini): "
MAX_CER_CELLS = 25_000_000  # ~10 dakikalık konuşmaya kadar CER hesaplanır
_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def read_transcript(path: Path) -> str:
    """.txt, .srt, .vtt veya meetscribe .json dosyasından düz metin çıkarır."""
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        return "\n".join(s.get("text", "") for s in data.get("segments", []))
    lines = []
    for line in raw.splitlines():
        if line.strip() in ("", "WEBVTT") or _SRT_INDEX.match(line) or _SRT_TIME.match(line):
            continue
        lines.append(line)
    return "\n".join(lines)


# Konuşma dilindeki yazımları standart yazıma çeviren kurallar (--loose).
# Model genelde standart yazar ("yapacağım"), insan duyduğu gibi yazar ("yapacam");
# bu fark gerçek bir tanıma hatası sayılmamalı.
_LOOSE_WORDS = {
    "burda": "burada", "orda": "orada", "şurda": "şurada", "nerde": "nerede",
    "bi": "bir", "şey": "şey", "napıyon": "ne yapıyorsun", "naber": "ne haber",
    "olcak": "olacak", "olcaz": "olacağız", "noldu": "ne oldu",
}
_LOOSE_RULES = [
    (re.compile(r"([ıiuü])yo(sun|lar|m|z|nuz|ruz)?$"), r"\1yor\2"),  # biliyo -> biliyor
    (re.compile(r"acam$"), "acağım"), (re.compile(r"ecem$"), "eceğim"),  # yapacam, edecem
    (re.compile(r"acaz$"), "acağız"), (re.compile(r"ecez$"), "eceğiz"),  # bakacaz
]


def loosen(word: str) -> str:
    if word in _LOOSE_WORDS:
        return _LOOSE_WORDS[word]
    for pattern, repl in _LOOSE_RULES:
        word = pattern.sub(repl, word)
    return word


def _lower_word(w: str) -> str:
    # "AI", "KPI" gibi kısaltmalarda Türkçe I→ı kuralı uygulanmaz
    # (kısa, tamamı büyük harf ve sadece İngilizce harfler: kısaltma kabul edilir)
    is_acronym = 1 < len(w) <= 5 and w.isupper() and w.isascii()
    return w.lower() if is_acronym else tr_lower(w)


def normalize(text: str, loose: bool = False) -> List[str]:
    words: List[str] = []
    for line in text.splitlines():
        line = _LABEL.sub("", line, count=1)
        line = line.replace("'", "").replace("’", "")  # "Whisper'ı" -> "whisperı"
        line = _NON_WORD.sub(" ", line)
        for w in line.split():
            w = _lower_word(w)
            words.extend((loosen(w) if loose else w).split())
    return words


@dataclass
class Alignment:
    ops: List[Tuple[str, str, str]] = field(default_factory=list)  # (tür, ref, hyp)

    def count(self, kind: str) -> int:
        return sum(1 for k, _, _ in self.ops if k == kind)


def align(ref: Sequence[str], hyp: Sequence[str]) -> Alignment:
    """Levenshtein hizalaması. ops türleri: ok, sub (değişti), del (silindi), ins (eklendi)."""
    n, m = len(ref), len(hyp)
    # dp[i][j]: ref[:i] ile hyp[:j] arasındaki en az işlem
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j - 1] + cost, dp[i - 1][j] + 1, dp[i][j - 1] + 1)

    ops: List[Tuple[str, str, str]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append(("ok" if ref[i - 1] == hyp[j - 1] else "sub", ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(("del", ref[i - 1], ""))
            i -= 1
        else:
            ops.append(("ins", "", hyp[j - 1]))
            j -= 1
    ops.reverse()
    return Alignment(ops)


@dataclass
class Score:
    wer: float
    cer: float
    ref_words: int
    hyp_words: int
    sub: int
    dele: int
    ins: int
    alignment: Alignment


def score(ref_text: str, hyp_text: str, loose: bool = False) -> Score:
    ref, hyp = normalize(ref_text, loose), normalize(hyp_text, loose)
    a = align(ref, hyp)
    errors = a.count("sub") + a.count("del") + a.count("ins")
    ref_chars, hyp_chars = list(" ".join(ref)), list(" ".join(hyp))
    if len(ref_chars) * len(hyp_chars) <= MAX_CER_CELLS:
        c = align(ref_chars, hyp_chars)
        cer = (c.count("sub") + c.count("del") + c.count("ins")) / max(len(ref_chars), 1)
    else:
        cer = float("nan")  # çok uzun kayıtta karakter hizalaması bellek/süre ister
    return Score(
        wer=errors / max(len(ref), 1),
        cer=cer,
        ref_words=len(ref), hyp_words=len(hyp),
        sub=a.count("sub"), dele=a.count("del"), ins=a.count("ins"),
        alignment=a,
    )


def report(s: Score, top: int = 10, show: bool = False) -> str:
    out = [
        f"WER: %{100 * s.wer:.1f}   (kelime hata oranı, düşük = iyi)",
        f"CER: %{100 * s.cer:.1f}   (karakter hata oranı)",
        f"Referans {s.ref_words} kelime, model {s.hyp_words} kelime: "
        f"{s.sub} yanlış, {s.dele} eksik, {s.ins} fazla",
    ]
    subs = Counter((r, h) for k, r, h in s.alignment.ops if k == "sub")
    if subs:
        out.append(f"\nEn sık karıştırılanlar (doğrusu → modelin yazdığı):")
        out += [f"  {n}x  {r} → {h}" for (r, h), n in subs.most_common(top)]
    dels = Counter(r for k, r, _ in s.alignment.ops if k == "del")
    if dels:
        out.append("Atlananlar: " + ", ".join(f"{w} ({n}x)" if n > 1 else w
                                              for w, n in dels.most_common(top)))
    ins = Counter(h for k, _, h in s.alignment.ops if k == "ins")
    if ins:
        out.append("Uydurulanlar/fazlalar: " + ", ".join(f"{w} ({n}x)" if n > 1 else w
                                                        for w, n in ins.most_common(top)))
    if show:
        out.append("\nHizalama ([doğru→yanlış], -eksik-, +fazla+):")
        parts = []
        for k, r, h in s.alignment.ops:
            parts.append({"ok": r, "sub": f"[{r}→{h}]", "del": f"-{r}-", "ins": f"+{h}+"}[k])
        out.append(" ".join(parts))
    return "\n".join(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m meetscribe.evaluate",
        description="Elle yazılmış referans metne göre WER/CER hesaplar.",
    )
    p.add_argument("reference", help="Doğru metin (elle yazılmış .txt)")
    p.add_argument("hypotheses", nargs="+",
                   help="Model çıktıları (.txt/.srt/.vtt/.json); birden çok verilirse karşılaştırılır")
    p.add_argument("--top", type=int, default=10, help="Kaç hata örneği gösterilsin")
    p.add_argument("--show", action="store_true", help="Kelime kelime hizalamayı göster")
    p.add_argument("--loose", action="store_true",
                   help="Konuşma dili yazımlarını eşitle (yapacam=yapacağım, biliyo=biliyor)")
    args = p.parse_args(argv)

    ref_path = Path(args.reference)
    paths = [ref_path] + [Path(h) for h in args.hypotheses]
    missing = [str(x) for x in paths if not x.is_file()]
    if missing:
        print(f"Hata: dosya bulunamadı: {', '.join(missing)}", file=sys.stderr)
        return 2

    ref_text = read_transcript(ref_path)
    results = []
    for h in args.hypotheses:
        s = score(ref_text, read_transcript(Path(h)), loose=args.loose)
        results.append((h, s))
        print(f"\n=== {h}")
        print(report(s, top=args.top, show=args.show))

    if len(results) > 1:
        print("\n=== Özet (en iyiden kötüye)")
        for h, s in sorted(results, key=lambda r: r[1].wer):
            print(f"  WER %{100 * s.wer:5.1f}   CER %{100 * s.cer:5.1f}   {h}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
