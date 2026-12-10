# meetscribe-tr 🎙️→📝

[![tests](https://github.com/burakkmert/meetscribe-tr/actions/workflows/tests.yml/badge.svg)](https://github.com/burakkmert/meetscribe-tr/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Türkçe toplantı, ses ve video kayıtlarını **tamamen yerel olarak** metne döken bir komut satırı aracı. Konuşmacıları ayırır ve konuşmadaki hitaplardan **kimin kim olduğunu bulur**. Kayıtlarınız bilgisayarınızdan dışarı çıkmaz.

```bash
meetscribe toplanti.mp4 --diarize --assign SPEAKER_02=Y
```

```text
SPEAKER_00: Aynı yolun yolcusuyuz. Bak aynı yolun yolcusuyuz.

SPEAKER_01: Ben çok tehlikeli ya. Benim gidecek yolum yok.

Y: Mesela ben sana X günaydın diyeceğim. Sen de günaydın de. X günaydın.

X (tahmini): Günaydın.
```

## Nasıl çalışır

```mermaid
flowchart LR
    A[🎙️ ses / video] --> B[faster-whisper<br/>kelime zaman damgalı metin]
    A --> C[pyannote<br/>kim ne zaman konuştu]
    B --> D[align.py<br/>cümle → konuşmacı]
    C --> D
    D --> E[names.py<br/>hitap ve tanıtmalardan isim]
    E --> F[📝 txt / srt / vtt / json]
```

1. **Transkripsiyon:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (`large-v3-turbo`) her kelimeyi zaman damgasıyla çıkarır.
2. **Konuşmacı ayırma:** [pyannote](https://github.com/pyannote/pyannote-audio) `community-1` sesi konuşmacılara böler.
3. **Eşleştirme:** Her cümle, zaman olarak en çok örtüştüğü konuşmacıya atanır. Konuşmacı yalnızca cümle sınırında değişebilir.
4. **İsim bulma:** "X günaydın" diyen kişi X değildir; hemen cevap veren muhtemelen X'tir. "Ben Okan" diyen kişi Okan'dır. Bahsetmeler ("Z hocam dediği…") hitap sayılmaz.

## Özellikler

- Ses (mp3, wav, m4a…) ve video (mp4, mkv…) girişi
- `.txt`, `.srt`, `.vtt`, `.json` çıktı
- Sessiz kısımları atlayan VAD filtresi
- GPU (CUDA) varsa otomatik kullanır, yoksa CPU'da int8 ile çalışır
- `--prompt` ile kurum içi terim ve isim ipucu verilebilir
- **Konuşmacı ayırma (v0.2):** `SPEAKER_00: … / SPEAKER_01: …` (pyannote community-1)
- **İsim bulma (v0.3):** "X günaydın" → cevap veren konuşmacı = X; `SPEAKER_01` yerine isim yazılır
- Her çalıştırma `outputs/test01`, `outputs/test02`… klasörüne kaydedilir

## Kurulum

```bash
git clone https://github.com/burakkmert/meetscribe-tr.git
cd meetscribe-tr
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -e ".[dev]"
```

**GPU (NVIDIA) için:** faster-whisper, CUDA 12 için cuBLAS ve cuDNN 9 kütüphanelerine ihtiyaç duyar.

```bash
pip install -e ".[dev,gpu]"
```

Bu komut kütüphaneleri pip ile kurar. Windows'ta DLL yollarını meetscribe kendisi ekler, ayrıca PATH ayarı yapmanız gerekmez.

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

## Konuşmacı ayırma (v0.2)

```bash
# 1) Ekran kartı destekli PyTorch, sonra pyannote
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
pip install -e ".[diarize]"
```

2. Hugging Face'te [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) sayfasındaki şartları kabul edin.
3. [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) adresinden **Read** token oluşturun ve ortam değişkenine koyun (koda yazmayın):

```powershell
$env:HF_TOKEN="hf_..."          # PowerShell (yalnızca o terminal için)
```

```bash
meetscribe toplanti.mp4 --diarize
meetscribe toplanti.mp4 --diarize --num-speakers 2   # sayı biliniyorsa daha doğru
```

Örnek `.txt` çıktısı:

```
SPEAKER_00: Mesela ben sana X günaydın diyeceğim. Sen de günaydın de. X günaydın.

SPEAKER_01: Günaydın.
```

Nasıl çalışır: Whisper her kelimeye zaman damgası verir, pyannote "kim ne zaman konuştu" aralıklarını çıkarır. Her kelime, zaman olarak en çok örtüştüğü konuşmacıya atanır; tek cümlede konuşmacı değişirse cümle bölünür (`src/meetscribe/align.py`).

## İsim bulma (v0.3)

Konuşmacı ayırma açıkken (`--diarize`) program, konuşmadaki ipuçlarından kimin kim olduğunu bulmaya çalışır. Ek model indirmez, kural tabanlıdır:

| İpucu | Örnek | Sonuç |
|---|---|---|
| Hitap | SPEAKER_00: "X günaydın." | SPEAKER_00 X **değil** |
| Cevap | ardından SPEAKER_01: "Günaydın." | SPEAKER_01 muhtemelen X |
| Tanıtma | "Merhaba, ben Okan." | konuşan kişi Okan |

Bahsetmeler hitap sayılmaz: "Z hocam dediği…", "X'in fikri…", "Okan Bey de geldi" gibi cümleler eşleşmeye katılmaz. Emin olunamayan konuşmacılar `SPEAKER_XX` olarak kalır; yanlış isim vermektense boş bırakmak tercih edilir.

```bash
# Katılımcı listesi verirseniz sadece bu isimler aranır (daha az yanlış eşleşme)
meetscribe toplanti.mp4 --diarize --names "Okan,Ayşe,Mert"

# Bildiğiniz eşleşmeyi elle verin (ör. kaydı alan kişi sizseniz)
meetscribe toplanti.mp4 --diarize --assign SPEAKER_02=Mert

# Modeli tekrar çalıştırmadan, önceki JSON çıktısı üzerinde sadece isim bulma
meetscribe outputs/test05/toplanti.json --names "Okan,Ayşe" --assign SPEAKER_02=Mert
```

**Kısa cevap düzeltmesi:** pyannote yarım saniyelik cevapları önceki konuşmacıya yazabiliyor. Bir kişi "X günaydın." dedikten hemen sonra aynı kişiye "Günaydın." yazılmışsa, bu cevap X'e verilir. X'in konuşmacı kimliği bilinmiyorsa satır `X (tahmini)` olarak işaretlenir. Kapatmak için `--no-echo-fix`.

Hangi ipucunun hangi sonuca yol açtığı `-f json` çıktısındaki `metadata.names` alanında görülebilir.

## Doğruluğu ölçmek (WER)

Kaydı dinleyip doğru metni elle `referans.txt` olarak yazın, sonra model çıktısıyla karşılaştırın:

```bash
python -m meetscribe.evaluate referans.txt outputs/test05/kayit.txt
# Birden çok çıktıyı karşılaştır (ör. --prompt ile ve onsuz):
python -m meetscribe.evaluate referans.txt outputs/test05/kayit.txt outputs/test06/kayit.txt
```

Örnek çıktı (sayılar temsilidir):

```text
WER: %18.4   (kelime hata oranı, düşük = iyi)
En sık karıştırılanlar (doğrusu → modelin yazdığı):
  1x  whisperı → bisperi
  1x  a → al
```

Konuşmacı etiketleri, noktalama ve büyük/küçük harf yok sayılır; sadece kelimeler karşılaştırılır. Referansı duyduğunuz gibi yazdıysanız (`yapacam`, `biliyo`, `burda`) `--loose` ekleyin; model bunları standart yazdığı için (`yapacağım`) aksi halde hata sayılır. Bu ölçüm v0.4'teki fine-tune'un gerçekten işe yarayıp yaramadığını göstermek için kullanılacak.

## İnternetsiz kullanım

Modeller bir kez indirildikten sonra bilgisayarınızda saklanır. İnternet yavaşsa veya yoksa, programın Hugging Face'e bağlanmaya çalışıp beklemesini önlemek için:

```powershell
$env:HF_HUB_OFFLINE="1"
```

## Fine-tune (v0.4, hazırlanıyor)

[`notebooks/kaggle_finetune.ipynb`](notebooks/kaggle_finetune.ipynb), Kaggle'ın ücretsiz T4 GPU'sunda `whisper-large-v3-turbo` modelini [ISSAI Turkish Speech Corpus](https://huggingface.co/datasets/issai/Turkish_Speech_Corpus) ile LoRA yöntemiyle eğitir. Veri Kaggle'a akış halinde iner; kendi bilgisayarınıza bir şey indirmeniz gerekmez.

1. Kaggle'da **New Notebook → File → Import Notebook** ile bu dosyayı açın.
2. **Settings:** Accelerator `GPU T4 x2`, Internet `On`.
3. *(İsteğe bağlı)* Toplantı test kaydınızı ve `referans.txt` dosyasını özel bir Kaggle veri seti (`meetscribe-test`) olarak ekleyin; notebook eğitim öncesi ve sonrası WER'i karşılaştırır.
4. **Run All.** Sonunda `meetscribe-tr-turbo-ct2.zip` çıkar; açıp `meetscribe toplanti.mp4 -m <klasör>` ile kullanın.

## Deney: ayarların doğruluğa etkisi

2 dakikalık, 3 kişilik, gürültülü ve şiveli gündelik bir konuşma kaydı elle yazıya döküldü (257 kelime) ve farklı ayarlarla üretilen transkriptler buna göre ölçüldü (`large-v3-turbo`, CPU int8, `--loose`):

| Ayar | WER | CER | Not |
|---|---|---|---|
| Whisper varsayılanları | %48,2 | %32,5 | "Gitsin. Gitsin. Gitsin…" tekrar döngüsü |
| Tekrar önleme + kelime zaman damgası + sessizlik atlama (2 sn) | %48,6 | %36,1 | Kaydın son 15 saniyesi kayboldu |
| **Tekrar önleme + kelime zaman damgası (şu anki varsayılan)** | **%37,0** | **%22,8** | |
| + uzun `--prompt` (isimler + 5 terim) | %48,6 | %36,1 | Model kaydın %88'inde durdu, son kısım yazılmadı |
| + kısa `--prompt` (sadece 2 isim) | %36,6 | %21,6 | 1 kelime fark; anlamlı bir iyileşme değil |

Çıkarımlar:

- `condition_on_previous_text=False` ve kelime zaman damgaları en büyük kazancı sağladı (~11 puan).
- Sessizlik atlama ve uzun prompt bu kayıtta zararlı oldu; ikisi de varsayılan olarak kapalı.
- Kalan hataların çoğu üst üste konuşma, dolgu kelimeleri ("tamam", "heh") ve şiveden kaynaklanıyor. Bunlar ayarla değil, fine-tune ile (v0.4) iyileştirilebilir.

## Bilinen sınırlar

- **Çok kısa cevaplar (< 1 sn)** yanlış kişiye atanabilir. pyannote'un bir sesi tanıması için genelde 1-2 saniyelik konuşma gerekir. Hemen ardından gelen tek kelimelik bir cevap ("X günaydın." → "Günaydın.") önceki konuşmacıya yazılabilir. Gerçek toplantılarda konuşmalar daha uzun olduğu için bu sorun daha az görülür.
- **Mikrofona uzaklık önemli:** Kaydı alan kişinin sesi baskın olur, uzaktaki kişilerin kısa sözleri kaçabilir. Telefonu masanın ortasına koymak sonucu iyileştirir.
- **Üst üste konuşma:** Aynı anda konuşulan kısımlar tek kişiye atanır; transkriptte de kelime hataları artar.
- **Şive ve argo:** Whisper genel Türkçe üzerine eğitildiği için yöresel söyleyişlerde hata yapabilir (v0.4'te fine-tune ile iyileştirilecek).
- **Hata ayıklama:** `-f json` çıktısındaki `metadata.diarization` alanında pyannote'un ham "kim ne zaman konuştu" sonucu bulunur. Konuşmacı hatası pyannote'tan mı, eşleştirmeden mi geliyor, buradan görülebilir.

## Testler

```bash
pytest
```

## Yol haritası

- [x] **v0.1:** Ses/video → txt/srt/vtt/json
- [x] **v0.2:** Konuşmacı ayırma (diarization) → `SPEAKER_00: …`
- [x] **v0.3:** Konuşmadan isim çözümleme ("Okan Bey günaydın" → SPEAKER_01 = Okan)
- [x] **Ölçüm:** WER/CER aracı ve ayar deneyi
- [ ] **v0.4:** Whisper'ı Türkçe toplantı verisiyle LoRA fine-tune etme + WER karşılaştırması

## Lisans

MIT
