# meetscribe-tr 🎙️→📝

Türkçe toplantı, ses ve video kayıtlarını **tamamen yerel olarak** metne döken bir komut satırı aracı. Altyapıda [faster-whisper](https://github.com/SYSTRAN/faster-whisper) var. Kayıtların bilgisayarından dışarı çıkmaz.

```bash
meetscribe toplanti.mp4 -f txt srt
```

## Özellikler (v0.1)

- Ses (mp3, wav, m4a…) ve video (mp4, mkv…) girişi
- `.txt`, `.srt`, `.vtt`, `.json` çıktı
- Sessiz kısımları atlayan VAD filtresi
- GPU (CUDA) varsa otomatik kullanır, yoksa CPU'da int8 ile çalışır
- `--prompt` ile kurum içi terim ve isim ipucu verilebilir

## Kurulum

```bash
git clone https://github.com/burakkmert/meetscribe-tr.git
cd meetscribe-tr
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -e ".[dev]"
```

**GPU (NVIDIA) için:** faster-whisper, CUDA 12 için cuBLAS ve cuDNN 9 kütüphanelerine ihtiyaç duyar.

- Linux: `pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"`
- Windows: faster-whisper README'sindeki "GPU" bölümünde anlatılan DLL paketini indirip PATH'e ekleyin.

GPU çalışmazsa araç `--device cpu` ile de çalışır, sadece daha yavaştır.

## Kullanım

```bash
# Varsayılan: Türkçe, large-v3-turbo, txt + srt
meetscribe kayit.m4a

# Tüm formatlar, ayrı klasöre
meetscribe toplanti.mp4 -f all -o ciktilar/

# 6 GB VRAM yetmezse
meetscribe toplanti.mp4 --compute-type int8_float16

# Daha hafif model / CPU
meetscribe kayit.mp3 -m small --device cpu

# Terim ipucu
meetscribe toplanti.mp4 --prompt "Okan Bey, Ayşe Hanım, KPI, sprint, Jira"
```

| Seçenek | Açıklama |
|---|---|
| `-f, --formats` | `txt srt vtt json` veya `all` |
| `-m, --model` | `tiny` … `large-v3-turbo`, ya da HF/yerel model yolu |
| `-l, --language` | Dil kodu (`tr`), otomatik tespit için `auto` |
| `--device` | `auto`, `cuda`, `cpu` |
| `--compute-type` | `float16`, `int8_float16`, `int8` |
| `--no-vad` | Sessizlik filtresini kapatır |
| `--prompt` | Modele ipucu metni verir |

## Testler

```bash
pytest
```

## Yol haritası

- [x] **v0.1:** Ses/video → txt/srt/vtt/json
- [ ] **v0.2:** Konuşmacı ayırma (diarization) → `SPEAKER_00: …`
- [ ] **v0.3:** Konuşmadan isim çözümleme ("Okan Bey günaydın" → SPEAKER_01 = Okan)
- [ ] **v0.4:** Whisper'ı Türkçe toplantı verisiyle LoRA fine-tune etme + WER karşılaştırması

## Lisans

MIT
