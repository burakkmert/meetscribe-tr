"""faster-whisper ile transkripsiyon.

faster-whisper, PyAV sayesinde video dosyalarından (mp4, mkv, ...) sesi
doğrudan okuyabilir; ayrıca ffmpeg ile ses çıkarmaya gerek yoktur.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Union

from .segment import Segment, Word


@dataclass
class TranscribeConfig:
    model: str = "large-v3-turbo"
    language: Optional[str] = "tr"  # None => otomatik dil tespiti
    device: str = "auto"  # "auto" | "cuda" | "cpu"
    compute_type: str = "default"  # "float16", "int8_float16", "int8", ...
    beam_size: int = 5
    vad: bool = True
    initial_prompt: Optional[str] = None  # kurum içi terimler, isimler vb.
    # Önceki cümleyi bağlam olarak kullanma: kapalıyken "Gitsin. Gitsin. Gitsin."
    # gibi tekrar döngüleri ve uydurmalar belirgin şekilde azalır.
    condition_on_previous_text: bool = False
    # Kelime düzeyinde zaman damgası: daha doğru segment sınırları sağlar ve
    # sessizlikte uydurulan metni atlamayı (hallucination_silence_threshold) açar.
    word_timestamps: bool = True
    hallucination_silence_threshold: Optional[float] = None  # testte konuşma kaybettirdi


def add_windows_cuda_dll_paths() -> None:
    """Windows'ta pip ile kurulan nvidia-cublas/cudnn DLL'lerini görünür yapar.

    `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12==9.*` DLL'leri
    site-packages/nvidia/*/bin altına koyar ama Windows bunları kendiliğinden
    bulamaz; "cublas64_12.dll is not found" hatası buradan gelir.
    """
    if os.name != "nt":
        return
    try:
        import nvidia  # namespace paketi
    except ImportError:
        return
    for base in getattr(nvidia, "__path__", []):
        for bin_dir in Path(base).glob("*/bin"):
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def resolve_device(device: str) -> str:
    if device != "auto":
        return device
    try:
        import ctranslate2

        return "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
    except Exception:
        return "cpu"


def resolve_compute_type(device: str, compute_type: str) -> str:
    if compute_type != "default":
        return compute_type
    # 6 GB VRAM için float16 rahat; CPU'da int8 hızlı ve hafif.
    return "float16" if device == "cuda" else "int8"


class Transcriber:
    def __init__(self, config: TranscribeConfig):
        add_windows_cuda_dll_paths()  # faster_whisper import edilmeden ÖNCE
        from faster_whisper import WhisperModel  # ağır import, geç yükle

        self.config = config
        self.device = resolve_device(config.device)
        self.compute_type = resolve_compute_type(self.device, config.compute_type)
        self.model = WhisperModel(
            config.model, device=self.device, compute_type=self.compute_type
        )

    def transcribe(
        self,
        audio: Union[str, "np.ndarray"],
        on_progress: Optional[Callable[[float, float], None]] = None,
        source: Optional[str] = None,
    ):
        """Dosya yolunu ya da 16 kHz ses dizisini metne döker.

        (segmentler, bilgi sözlüğü) döner.
        """
        cfg = self.config
        raw_segments, info = self.model.transcribe(
            audio,
            language=cfg.language,
            beam_size=cfg.beam_size,
            vad_filter=cfg.vad,
            initial_prompt=cfg.initial_prompt,
            condition_on_previous_text=cfg.condition_on_previous_text,
            word_timestamps=cfg.word_timestamps,
            hallucination_silence_threshold=(
                cfg.hallucination_silence_threshold if cfg.word_timestamps else None
            ),
        )

        segments: List[Segment] = []
        for s in raw_segments:  # generator: transkripsiyon burada çalışır
            words = [Word(w.start, w.end, w.word) for w in (s.words or [])]
            segments.append(Segment(start=s.start, end=s.end, text=s.text, words=words))
            if on_progress:
                on_progress(s.end, info.duration)

        meta = {
            "source": source or (audio if isinstance(audio, str) else None),
            "model": cfg.model,
            "device": self.device,
            "compute_type": self.compute_type,
            "language": info.language,
            "language_probability": round(info.language_probability, 4),
            "duration": round(info.duration, 2),
        }
        return segments, meta


def load_audio(path: str):
    """Ses/video dosyasını 16 kHz mono float32 diziye çevirir (PyAV ile)."""
    from faster_whisper import decode_audio

    return decode_audio(path, sampling_rate=16000)


def print_progress(current: float, total: float) -> None:
    pct = min(100.0, 100.0 * current / total) if total else 0.0
    sys.stderr.write(f"\r  ilerleme: %{pct:5.1f}")
    sys.stderr.flush()
