"""Komut satırı arayüzü.

Örnekler:
    meetscribe toplanti.mp4 -f srt txt
    meetscribe toplanti.mp4 --diarize --names "Okan,Ayşe,Burak"
    # Önceki bir çıktının JSON'u üzerinde sadece isim bulmayı tekrar çalıştır:
    meetscribe outputs/test05/toplanti.json --names "Okan,Ayşe" --assign SPEAKER_02=Burak
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from . import __version__
from .formatters import FORMATTERS


def next_run_dir(base: Path, prefix: str = "test") -> Path:
    """base içinde bir sonraki boş klasörü döner: test01, test02, ..."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    nums = [
        int(m.group(1))
        for p in base.glob(f"{prefix}*")
        if p.is_dir() and (m := pattern.match(p.name))
    ] if base.exists() else []
    return base / f"{prefix}{(max(nums) + 1 if nums else 1):02d}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="meetscribe",
        description="Ses/video kayıtlarını metne döker (faster-whisper).",
    )
    p.add_argument("inputs", nargs="+",
                   help="Ses/video dosyaları ya da daha önce üretilmiş .json çıktıları "
                        "(JSON verilirse model çalışmaz, sadece isim bulma yapılır)")
    p.add_argument("-o", "--output-dir", default="outputs",
                   help="Ana çıktı klasörü (varsayılan: outputs). Her çalıştırma "
                        "içinde yeni bir test01, test02... klasörü açar")
    p.add_argument("--run-name", default=None,
                   help="Otomatik testNN yerine klasör adı ver (ör. toplanti_pazartesi)")
    p.add_argument("-f", "--formats", nargs="+", default=["txt", "srt"],
                   choices=list(FORMATTERS) + ["all"],
                   help="Çıktı formatları (varsayılan: txt srt)")
    p.add_argument("-m", "--model", default="large-v3-turbo",
                   help="Whisper modeli: tiny, base, small, medium, large-v3, "
                        "large-v3-turbo veya HF/yerel yol")
    p.add_argument("-l", "--language", default="tr",
                   help="Dil kodu; otomatik tespit için 'auto'")
    p.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    p.add_argument("--compute-type", default="default",
                   help="float16, int8_float16, int8 ... (VRAM yetmezse int8_float16)")
    p.add_argument("--beam-size", type=int, default=5)
    p.add_argument("--no-vad", action="store_true",
                   help="Sessizlik filtresini (VAD) kapat")
    p.add_argument("--prompt", default=None,
                   help="Modele ipucu metni (ör. kurum içi terimler, isimler)")
    p.add_argument("--condition", action="store_true",
                   help="Önceki metni bağlam olarak kullan (tutarlılık artar, "
                        "ama tekrar/uydurma riski de artar)")
    p.add_argument("--silence-threshold", type=float, default=0.0,
                   help="Bu kadar saniyeden uzun sessizlikte uydurulan metni atla "
                        "(ör. 2.0). Gerçek konuşmayı da atlayabilir; varsayılan: 0 = kapalı")
    p.add_argument("--no-word-timestamps", action="store_true",
                   help="Kelime düzeyi zaman damgalarını kapat (biraz daha hızlı)")
    g = p.add_argument_group("konuşmacı ayırma (v0.2)")
    g.add_argument("-d", "--diarize", action="store_true",
                   help="Konuşmacıları ayır: SPEAKER_00, SPEAKER_01, ... "
                        "(pyannote.audio ve HF_TOKEN gerekir)")
    g.add_argument("--num-speakers", type=int, default=None,
                   help="Konuşmacı sayısı biliniyorsa verin (doğruluğu artırır)")
    g.add_argument("--min-speakers", type=int, default=None)
    g.add_argument("--max-speakers", type=int, default=None)
    g.add_argument("--hf-token", default=None,
                   help="Hugging Face token (varsayılan: HF_TOKEN ortam değişkeni)")
    n = p.add_argument_group("isim bulma (v0.3)")
    n.add_argument("--names", default=None,
                   help="Katılımcı isimleri, virgülle: \"Okan,Ayşe,Burak\". Verilirse "
                        "sadece bu isimler aranır (yanlış eşleşme azalır)")
    n.add_argument("--assign", action="append", default=[], metavar="SPEAKER_XX=İsim",
                   help="Bilinen eşleşmeyi elle ver; birden çok kez kullanılabilir")
    n.add_argument("--no-names", action="store_true",
                   help="İsim bulmayı kapat, SPEAKER_XX etiketleri kalsın")
    n.add_argument("--no-echo-fix", action="store_true",
                   help="'Berat günaydın. Günaydın.' gibi kendi kendine cevap "
                        "görünen kısa selamları düzeltme")
    p.add_argument("-V", "--version", action="version",
                   version=f"%(prog)s {__version__}")
    return p


def load_json_result(path: Path):
    from .segment import Segment

    data = json.loads(path.read_text(encoding="utf-8"))
    segments = [Segment.from_dict(d) for d in data.get("segments", [])]
    meta = data.get("metadata", {})
    meta["reprocessed_from"] = str(path)
    return segments, meta


def resolve_names(segments, meta, args, manual) -> None:
    from .names import NameFinder, apply_names, fix_echo_replies, summary_lines

    speakers = sorted({s.speaker for s in segments if s.speaker})
    if not speakers:
        return
    names = args.names.split(",") if args.names else None
    finder = NameFinder(names)
    result = finder.resolve(segments, manual=manual)
    apply_names(segments, result.mapping)
    meta["names"] = result.to_dict()
    print("\n  isimler:", file=sys.stderr)
    for line in summary_lines(result, speakers):
        print(f"    {line}", file=sys.stderr)

    if not args.no_echo_fix:
        changes = fix_echo_replies(segments, finder, result.mapping)
        meta["names"]["kısa_cevap_düzeltmeleri"] = changes
        for ch in changes:
            print(f"    düzeltme {ch['zaman']:.1f} sn: \"{ch['cümle']}\" "
                  f"{ch['eski']} → {ch['yeni']}", file=sys.stderr)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    formats = list(FORMATTERS) if "all" in args.formats else args.formats

    inputs = [Path(x) for x in args.inputs]
    missing = [str(x) for x in inputs if not x.is_file()]
    if missing:
        print(f"Hata: dosya bulunamadı: {', '.join(missing)}", file=sys.stderr)
        return 2

    try:
        from .names import parse_assignments

        manual = parse_assignments(args.assign)
    except ValueError as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 2

    media = [p for p in inputs if p.suffix.lower() != ".json"]
    transcriber = diarizer = None

    if media:
        from .transcriber import TranscribeConfig, Transcriber

        hf_token = args.hf_token or os.environ.get("HF_TOKEN")
        if args.diarize and not hf_token:
            print("Hata: --diarize için Hugging Face token gerekli.\n"
                  "  PowerShell:  $env:HF_TOKEN=\"hf_...\"\n"
                  "  Linux/Mac:   export HF_TOKEN=hf_...", file=sys.stderr)
            return 2

        config = TranscribeConfig(
            model=args.model,
            language=None if args.language == "auto" else args.language,
            device=args.device,
            compute_type=args.compute_type,
            beam_size=args.beam_size,
            vad=not args.no_vad,
            initial_prompt=args.prompt,
            condition_on_previous_text=args.condition,
            word_timestamps=not args.no_word_timestamps,
            hallucination_silence_threshold=args.silence_threshold or None,
        )

        print(f"Model yükleniyor: {config.model} ...", file=sys.stderr)
        transcriber = Transcriber(config)
        print(f"Cihaz: {transcriber.device} ({transcriber.compute_type})", file=sys.stderr)

        if args.diarize:
            from .diarize import Diarizer

            print("Konuşmacı ayırma modeli yükleniyor ...", file=sys.stderr)
            try:
                diarizer = Diarizer(hf_token, device=transcriber.device)
            except RuntimeError as e:
                print(f"Hata: {e}", file=sys.stderr)
                return 3

    base = Path(args.output_dir)
    out_dir = base / args.run_name if args.run_name else next_run_dir(base)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Çıktı klasörü: {out_dir}", file=sys.stderr)

    for path in inputs:
        print(f"\n▶ {path.name}", file=sys.stderr)
        t0 = time.time()

        if path.suffix.lower() == ".json":
            segments, meta = load_json_result(path)
        else:
            from .transcriber import load_audio, print_progress

            audio = load_audio(str(path))
            segments, meta = transcriber.transcribe(
                audio, on_progress=print_progress, source=str(path)
            )
            # Hangi çıktının hangi ayarla üretildiği sonradan belli olsun
            meta["settings"] = {
                "prompt": config.initial_prompt,
                "beam_size": config.beam_size,
                "vad": config.vad,
                "condition_on_previous_text": config.condition_on_previous_text,
                "word_timestamps": config.word_timestamps,
                "silence_threshold": config.hallucination_silence_threshold,
                "diarize": diarizer is not None,
                "num_speakers": args.num_speakers,
            }

            if diarizer is not None:
                from .align import assign_speakers

                print("\n  konuşmacılar ayrılıyor ...", file=sys.stderr, end="")
                turns = diarizer.diarize(
                    audio,
                    num_speakers=args.num_speakers,
                    min_speakers=args.min_speakers,
                    max_speakers=args.max_speakers,
                )
                segments = assign_speakers(segments, turns)
                speakers = sorted({s.speaker for s in segments if s.speaker})
                meta["speakers"] = speakers
                # Ham diarization çıktısı: hata ayıklama için JSON'a yazılır
                meta["diarization"] = [
                    {"start": round(t.start, 3), "end": round(t.end, 3), "speaker": t.speaker}
                    for t in turns
                ]
                print(f" {len(speakers)} konuşmacı bulundu", file=sys.stderr, end="")

        if not args.no_names:
            resolve_names(segments, meta, args, manual)

        elapsed = time.time() - t0
        meta["elapsed_seconds"] = round(elapsed, 2)

        for fmt in formats:
            fn = FORMATTERS[fmt]
            content = fn(segments, meta) if fmt == "json" else fn(segments)
            out_path = out_dir / f"{path.stem}.{fmt}"
            out_path.write_text(content, encoding="utf-8")
            print(f"\n  ✓ {out_path}", file=sys.stderr, end="")

        if path.suffix.lower() != ".json":
            speed = meta["duration"] / elapsed if elapsed else 0
            print(f"\n  süre: {meta['duration']:.0f} sn ses, {elapsed:.0f} sn işlem "
                  f"(~{speed:.1f}x gerçek zaman)", file=sys.stderr)
        else:
            print("", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
