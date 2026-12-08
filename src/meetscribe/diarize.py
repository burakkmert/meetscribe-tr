"""pyannote ile konuşmacı ayırma (diarization).

Kurulum (önce ekran kartı destekli PyTorch, sonra pyannote):
    pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
    pip install pyannote.audio

Hugging Face'te pyannote/speaker-diarization-community-1 sayfasındaki
kullanım şartlarını kabul edip bir "Read" token oluşturun ve HF_TOKEN
ortam değişkenine koyun. Token'ı asla koda yazmayın.

Not: Sesi pyannote'a dosya yolu olarak değil, hafızadaki dalga formu olarak
veriyoruz. Böylece pyannote'un ses okuyucusu (torchcodec) devreye girmez;
Windows'ta sık görülen "AudioDecoder is not defined" hatasından kaçınılır.
"""

from typing import List, Optional

import numpy as np

from .segment import SpeakerTurn

MODEL_ID = "pyannote/speaker-diarization-community-1"
SAMPLE_RATE = 16000


class Diarizer:
    def __init__(self, token: Optional[str], device: str = "cuda"):
        try:
            import torch
            from pyannote.audio import Pipeline
        except ImportError as e:
            raise RuntimeError(
                "Konuşmacı ayırma için pyannote.audio gerekli:\n"
                "  pip install torch torchaudio --index-url "
                "https://download.pytorch.org/whl/cu128\n"
                "  pip install pyannote.audio"
            ) from e

        self._torch = torch
        try:
            self.pipeline = Pipeline.from_pretrained(MODEL_ID, token=token)
        except Exception as e:
            raise RuntimeError(
                f"{MODEL_ID} yüklenemedi. Kontrol edin:\n"
                "  1) Model sayfasındaki şartları kabul ettiniz mi?\n"
                "  2) HF_TOKEN doğru mu? (huggingface.co/settings/tokens)\n"
                f"Asıl hata: {e}"
            ) from e
        if self.pipeline is None:
            raise RuntimeError(
                f"{MODEL_ID} için erişim yok: şartları kabul edip token'ı kontrol edin."
            )

        if device == "cuda" and torch.cuda.is_available():
            self.pipeline.to(torch.device("cuda"))
            self.device = "cuda"
        else:
            self.device = "cpu"

    def diarize(
        self,
        audio: np.ndarray,
        num_speakers: Optional[int] = None,
        min_speakers: Optional[int] = None,
        max_speakers: Optional[int] = None,
    ) -> List[SpeakerTurn]:
        """16 kHz mono float32 ses dizisini konuşmacılara ayırır."""
        waveform = self._torch.from_numpy(np.ascontiguousarray(audio)).unsqueeze(0)
        kwargs = {}
        if num_speakers:
            kwargs["num_speakers"] = num_speakers
        if min_speakers:
            kwargs["min_speakers"] = min_speakers
        if max_speakers:
            kwargs["max_speakers"] = max_speakers

        output = self.pipeline({"waveform": waveform, "sample_rate": SAMPLE_RATE}, **kwargs)

        # pyannote 4: "exclusive" çıktıda aynı anda tek konuşmacı olur;
        # transkriptle eşleştirmek için en uygunu bu.
        annotation = getattr(output, "exclusive_speaker_diarization", None)
        if annotation is None:
            annotation = getattr(output, "speaker_diarization", output)  # pyannote 3

        return [
            SpeakerTurn(start=turn.start, end=turn.end, speaker=str(speaker))
            for turn, _, speaker in annotation.itertracks(yield_label=True)
        ]
