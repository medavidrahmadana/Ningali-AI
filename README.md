# Ningali-AI

Detektor CCTV lokal, **gratis**, dan ringan untuk pengembangan pribadi. Fokus tahap 1:

```text
video/RTSP -> YOLO -> cek jam + zona -> snapshot + alert Telegram
```

Tahap 2 (opsional): kirim frame ke VLM (Gemini free tier / Ollama lokal) supaya alert punya narasi seperti di contoh Awera.

## Kenapa gratis?

| Bagian | Pilihan | Catatan |
|---|---|---|
| Runtime | Python 3.10+ | gratis |
| Deteksi | `ultralytics` YOLOv8n | gratis; weight diunduh otomatis saat pertama jalan |
| Video | `opencv-python-headless` | gratis |
| Notifikasi | Telegram Bot API via `requests` | gratis |
| Narasi | Gemini free tier **atau** Ollama lokal | opsional; Ollama benar-benar offline |

Tidak ada API berbayar yang wajib. Kalau Telegram kosong, alert tetap muncul di terminal (mode log).

## Setup cepat (Windows)

1. Pasang Python 3.10+ (centang **Add Python to PATH** saat install).
2. Dari folder project, jalankan:
   ```bat
   setup.bat
   ```
   Script ini membuat `.venv`, memasang PyTorch versi CPU (lebih kecil), lalu dependency lain.
3. Copy `.env.example` -> `.env` (setup sudah melakukan ini otomatis). Edit kalau perlu.

## Uji tanpa CCTV

```bat
run_sample.bat
```

Ini membuat video sintetis `data/sample_yard.mp4` lalu menjalankan pipeline dengan deteksi gerak (`--dry-run`) dan tanpa pembatasan jam (`--ignore-schedule`). Cocok untuk memastikan alur alert jalan sebelum memasang RTSP/YOLO.

Kalau sudah terpasang YOLO dan ingin memakainya:

```bat
.venv\Scripts\activate.bat
python tools\make_sample_video.py
python -m src.main --ignore-schedule --max-frames 120
```

## Pakai CCTV asli (RTSP)

Edit `.env`:

```env
SOURCE_TYPE=rtsp
RTSP_URL=rtsp://user:password@192.168.1.64:554/Streaming/Channels/101
CAMERA_NAME=CAM 04 - MATERIAL YARD
START_HOUR=22
END_HOUR=5
ROI_POLYGON=0.15,0.52,0.85,0.52,0.85,0.88,0.15,0.88
```

Lalu jalankan:

```bat
python -m src.main
```

Atau override cepat:

```bat
python -m src.main --rtsp "rtsp://user:pass@IP:554/path"
```

Tips: kalau CCTV hanya ONVIF atau butuh port tertentu, cek dulu dengan VLC/ffprobe sebelum menyalahkan kode.

## Telegram (disarankan, tapi opsional)

1. Buka Telegram, cari `@BotFather`, kirim `/newbot`, simpan token.
2. Cari `@userinfobot` untuk mendapat chat ID kamu.
3. Isi di `.env`:
   ```env
   TELEGRAM_BOT_TOKEN=123456:ABC...
   TELEGRAM_CHAT_ID=987654321
   ```
4. Tanpa kredensial, aplikasi tetap jalan dan mencetak `[ALERT] ...` di terminal.

## Narasi VLM (tahap 2)

Gemini (paling mudah):

```env
VLM_ENABLED=true
VLM_PROVIDER=gemini
VLM_MODEL=gemini-3.6-flash
GEMINI_API_KEY=...
```

Ollama (benar-benar lokal & gratis):

```bat
ollama pull llava:7b
```

```env
VLM_ENABLED=true
VLM_PROVIDER=ollama
VLM_MODEL=llava:7b
OLLAMA_HOST=http://localhost:11434
```

VLM hanya dipanggil **saat alert benar-benar terjadi**, bukan tiap frame. Kalau gagal, alert dasar tetap terkirim.

## Struktur

```text
src/
  config.py     -> baca .env + validasi
  capture.py    -> baca file/RTSP + reconnect
  detector.py   -> YOLO (+ MotionTestDetector untuk --dry-run)
  rules.py      -> jam, ROI polygon, cooldown
  notifier.py   -> Telegram / log
  vlm.py        -> Gemini / Ollama
  pipeline.py   -> orchestrasi + HUD ala screenshot
  main.py       -> CLI
tools/
  make_sample_video.py
data/           -> video sample (diabaikan git)
outputs/        -> snapshot alert (diabaikan git)
```

## Batas yang disengaja sekarang

- Belum multi-kamera (satu proses = satu sumber).
- Belum simpan clip video, hanya snapshot JPEG.
- Kelas khusus (semen, forklift) belum ada: butuh data + fine-tuning.
- `--dry-run` **hanya untuk tes**, jangan dipakai produksi.

## Perintah berguna

```bat
python -m src.main --dry-run --ignore-schedule --max-frames 120
python -m src.main --preview
python -m src.main --conf 0.6
python -m src.main --vlm on
python -m src.main --video data/sample_yard.mp4 --ignore-schedule
```

## Ganti nama & teks tampilan ala screenshot

Tidak perlu edit kode untuk nama/banner. Edit `.env`:

```env
CAMERA_NAME=RUANGAN - CAM 01
ALERT_BANNER=ADA ORANG BERJALAN
ACTIVITY_LABEL=orang berjalan
```

- `CAMERA_NAME` → teks di header atas snapshot.
- `ALERT_BANNER` → tulisan di kotak oranye (pengganti `LOADING AFTER HOURS`).
- `ACTIVITY_LABEL` → teks aktivitas di caption alert. Kosongkan kalau mau memakai label YOLO (`person`, `truck`, `car`).

Kalau ingin mengubah gambar/HUD lebih dalam (warna, posisi kotak, font), edit fungsi `_draw_hud()` di `src/pipeline.py`.

## Coba langsung di ruangan (webcam)

`.env` sudah saya set untuk skenario ini:

```env
SOURCE_TYPE=webcam
CAMERA_INDEX=0
IGNORE_SCHEDULE=true
COOLDOWN_SECONDS=10
ROI_POLYGON=0,0,1,0,1,1,0,1
SHOW_PREVIEW=true
```

Jalankan:

```bat
python -m src.main --dry-run
```

Artinya:

- Memakai webcam index `0` (kalau tidak terdeteksi, coba `--webcam 1`).
- `--dry-run` = deteksi **gerak**, jadi begitu ada orang lewat/lampu berubah → alert.
- Jam diabaikan, jadi bisa dicoba siang hari.
- Cooldown 10 detik supaya tidak spam.
- Jendela preview muncul; tekan **ESC** untuk berhenti.

Kalau webcam tidak terbuka:

```bat
python -m src.main --webcam 1 --dry-run
```

Atau cek daftar kamera di Windows: **Settings → Bluetooth & devices → Camera**.

Setelah yakin, baru ganti ke YOLO asal dengan menghapus `--dry-run`:

```bat
python -m src.main
```

## Pakai CCTV ruangan yang sudah ada (RTSP)

`.env` sekarang sudah diset ke mode RTSP:

```env
SOURCE_TYPE=rtsp
RTSP_URL=
CAMERA_NAME=CCTV RUANGAN - CAM 01
```

Isi `RTSP_URL` dengan URL stream kamera ruangan kamu. Contoh format umum:

```text
Hikvision : rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101
Dahua     : rtsp://user:pass@192.168.1.65:554/cam/realmonitor?channel=1&subtype=0
Reolink   : rtsp://user:pass@192.168.1.66:554/h264Preview_01_main
Axis      : rtsp://user:pass@192.168.1.67:554/axis-media/media.amp
TP-Link   : rtsp://user:pass@192.168.1.68:554/stream1
```

Cek dulu koneksinya sebelum menjalankan detector:

```bat
python tools/test_rtsp.py
```

Atau tanpa `.env`:

```bat
python tools/test_rtsp.py "rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101"
```

Kalau berhasil, keluar resolusi/FPS dan file `outputs/rtsp_test.jpg`.

Setelah itu jalankan:

```bat
python -m src.main --dry-run
```

`--dry-run` dipakai dulu supaya yang memicu alert adalah **pergerakan** di CCTV ruangan, tanpa menunggu YOLO mengenali orang. Nanti kalau sudah stabil, hapus `--dry-run` untuk pakai YOLO.

Kalau CCTV hanya ONVIF / tidak tahu URL-nya, biasanya URL bisa dilihat di aplikasi vendor kamera (Hik-Connect, DMSS, Reolink App, dll) atau di menu **Network → RTSP** pada web interface kamera.

## Sementara pakai webcam, setup CCTV tetap disimpan

Kalau belum punya akses RTSP, jangan ubah `.env` (itu sudah disiapkan untuk CCTV). Pakai file konfigurasi terpisah:

```text
.env        -> setup CCTV / RTSP (dibiarkan)
.env.webcam -> setup webcam laptop (dipakai sekarang)
```

Jalankan:

```bat
run_webcam.bat
```

Atau manual:

```bat
python -m src.main --env .env.webcam --dry-run
```

Kalau webcam index 0 tidak terbuka:

```bat
python -m src.main --env .env.webcam --webcam 1 --dry-run
```

Nanti kalau URL RTSP CCTV sudah ada, tinggal isi `RTSP_URL` di `.env` dan jalankan tanpa `--env`:

```bat
python -m src.main --dry-run
```

## Output & cara ngetes webcam

Jalankan tes cepat (60 frame, tanpa jendela preview, lalu tampilkan snapshot terbaru):

```bat
test_webcam.bat
```

Atau manual:

```bat
python -m src.main --env .env.webcam --dry-run --no-preview --max-frames 10
```

Output muncul di tiga tempat:

| Tempat | Isi |
|---|---|
| Terminal | log `[INFO] capture: Sumber video terbuka: 0`, `[ALERT] ...`, `Selesai. Total frame dibaca: N` |
| Folder `outputs/` | file JPEG `WEBCAM_LAPTOP_CAM_01_YYYYMMDD-HHMMSS.jpg` |
| Telegram | foto + caption (kalau token & chat ID sudah diisi) |

Buka folder output:

```bat
explorer outputs
```

Atau lihat dari terminal:

```bat
powershell -Command "Get-ChildItem outputs -File | Sort-Object LastWriteTime -Descending | Select-Object -First 5 Name,Length,LastWriteTime"
```

Kalau alert tidak muncul saat kamu bergerak, turunkan sensitivitas di `.env.webcam`:

```env
MOTION_MIN_AREA=80
```

Kalau terlalu sering alert tanpa sebab, naikkan:

```env
MOTION_MIN_AREA=300
```

## Kotaknya banyak / bukan ke orang?

Itu karena `--dry-run` = deteksi **gerak**, bukan orang. Sekarang mode ini hanya menggambar **satu kotak gerakan terbesar** dengan label `gerakan (test)`.

Kalau mau kotak benar-benar mengarah ke **orang**, pakai YOLO (tanpa `--dry-run`):

```bat
run_webcam_yolo.bat
```

Atau manual:

```bat
.\.venv\Scripts\python.exe -m src.main --env .env.webcam
```

Perbandingan:

| Mode | perintah | Kotak |
|---|---|---|
| Tes gerak | `run_webcam.bat` / `--dry-run` | 1 kotak `gerakan (test)` |
| Orang asli | `run_webcam_yolo.bat` | kotak `person` dari YOLO |

Kalau YOLO belum mendeteksi wajah/orang, turunkan `CONF_THRESHOLD` di `.env.webcam` ke `0.25`. Kalau terlalu banyak false positive, naikkan ke `0.5`.

## Live preview + snapshot setelah 10 detik

Jalankan:

```bat
run_webcam_yolo.bat
```

Sekarang perilakunya:

1. Jendela preview langsung muncul.
2. Selama ada kotak `person` **dan** frame sedang bergerak, muncul progress bar:
   ```text
   MENUNGGU 4/10 dtk
   ```
3. Kalau orangnya hilang atau diam, timer **di-reset ke 0**.
4. Setelah penuh **10 detik**, baru snapshot + alert dikirim.
5. Setelah alert, timer di-reset lagi dan cooldown 10 detik berlaku.

Konfigurasi di `.env.webcam`:

```env
DWELL_SECONDS=10
REQUIRE_MOTION=true
SHOW_PREVIEW=true
```

- `DWELL_SECONDS=10` → lama orang harus terdeteksi sebelum snapshot.
- `REQUIRE_MOTION=true` → orang harus bergerak, bukan cuma berdiri diam.
- `SHOW_PREVIEW=true` → jendela live tampil.

Kalau mau lebih cepat saat testing, sementara ubah ke:

```env
DWELL_SECONDS=3
```

Lalu kembalikan ke `10` setelah yakin. Tekan **ESC** di jendela preview untuk berhenti.

## Deteksi gestur: angkat tangan kanan / gestur metal 🤘

YOLO hanya mengenali `person`, bukan gestur. Untuk kalimat seperti:

```text
Ada orang yang mengangkat tangan kanannya.
```

atau:

```text
Orang itu membuat gestur metal/horns.
```

pakai **VLM**. Di `.env.webcam` saya sudah siapkan:

```env
VLM_ENABLED=true
VLM_PROVIDER=gemini
VLM_MODEL=gemini-3.6-flash
GEMINI_API_KEY=
VLM_PROMPT_HINT=Perhatikan tangan orang. Sebutkan secara spesifik jika ada yang mengangkat tangan kanan atau tangan kiri, atau membuat gestur metal/horns ...
```

Yang perlu kamu lakukan:

1. Isi `GEMINI_API_KEY` di `.env.webcam` dengan API key Gemini (free tier dari Google AI Studio).
2. Jalankan:
   ```bat
   run_webcam_yolo.bat
   ```
3. Saat alert 10 detik terpenuhi, VLM membaca frame dan narasinya ikut masuk ke caption:
   ```text
   🚨 WEBCAM LAPTOP - CAM 01
   Aktivitas orang berjalan terdeteksi ... selama 10 detik ...
   🧠 Orang mengangkat tangan kanannya, dengan jari tengah dan manis terlipat menyerupai gestur metal.
   ```

Catatan jujur:

- Akurasi bergantung pada cahaya, sudut kamera, dan seberapa jelas tangan terlihat.
- Kalau gestur cuma muncul 1–2 detik, bisa saja tidak terbaca karena VLM dipanggil **saat alert terjadi** (setelah 10 detik).
- Kalau API key kosong, VLM otomatis mati dan alert dasar tetap jalan — tidak crash.

Alternatif tanpa API key: pakai Ollama lokal:

```env
VLM_PROVIDER=ollama
VLM_MODEL=llava:7b
OLLAMA_HOST=http://localhost:11434
```

dengan menjalankan `ollama pull llava:7b` dulu.

### Kalau muncul error 404 dari Gemini

Model lama seperti `gemini-2.0-flash` sudah di-*shut down* Google. Kode sekarang otomatis mencoba fallback:

```text
gemini-3.6-flash -> gemini-2.5-flash -> gemini-flash-latest
```

Jadi cukup pakai `VLM_MODEL=gemini-3.6-flash`. Log akan menampilkan model mana yang langsung aktif, misalnya:

```text
[INFO] vlm: Gemini aktif memakai model gemini-3.6-flash
```

Pesan error juga sudah **tidak menampilkan API key** lagi.

Keamanan: kalau API key pernah muncul di screenshot/log/chat, **regenerate di Google AI Studio** lalu ganti di `.env.webcam`.

### VLM aktif tapi narasi `🧠` tidak muncul

Pada model Gemini 3.x, `maxOutputTokens` **termasuk thinking token**. Kalau limitnya kecil, jawaban bisa habis sebelum sempat ditulis. Default sekarang:

```env
VLM_MAX_TOKENS=2048
VLM_THINKING_BUDGET=-1
```

Kalau masih kosong, terminal akan muncul:

```text
[WARNING] Gemini model ... mengembalikan teks kosong (finishReason=...)
```

Coba paksa thinking mati:

```env
VLM_THINKING_BUDGET=0
```

Atau ganti ke model non-thinking:

```env
VLM_MODEL=gemini-2.5-flash
```

## Narasi AI juga muncul di live preview

Selain masuk ke caption terminal/Telegram, teks VLM sekarang digambar langsung di jendela preview sebagai panel kecil bertanda **AI** di bagian bawah:

```text
AI  Orang mengangkat tangan kanannya,
    jari tengah dan manis terlipat
    menyerupai gestur metal.
```

Panel ini muncul setelah alert pertama berhasil mendapat narasi dari VLM, dan tetap tampil sampai alert berikutnya. Kalau VLM mengembalikan teks kosong, panel tidak ditampilkan (cek log `finishReason` di terminal).

## Snapshot: tetap pakai banner/HUD

File JPEG yang disimpan **memakai tampilan yang sama dengan preview**, yaitu:

- nama kamera + jam di header,
- banner `ADA ORANG BERJALAN`,
- ROI + kotak `person`,
- indikator `REC`,
- panel AI saat narasi sudah tersedia.

Alurnya:

1. Saat alert terpenuhi, snapshot diambil **seketika** dengan banner + box + REC.
2. VLM jalan di background.
3. Begitu narasi datang, snapshot yang sama **digambar ulang** supaya panel AI ikut masuk, dengan banner tetap dipaksa tampil.

Jadi hasil akhir snapshot ada semuanya, bukan foto polos. Narasi VLM tetap pendek (1 kalimat, ±20 kata), misalnya:

```text
Seorang pria di depan kamera sambil berpose metal.
```

Caption lengkap tetap ada di terminal/Telegram.

## Preview tidak kedip & tidak freeze saat snapshot

Perbaikan terakhir:

- **VLM jalan di background thread.** Jendela preview tetap berjalan saat Gemini masih berpikir. Teks AI menyusul, lalu snapshot otomatis di-update dengan panel AI terbaru.
- **Gerakan pakai hold 2 detik** (`MOTION_HOLD_SECONDS=2`), jadi progress tidak reset karena noise/kedip cahaya.
- **Banner alert ditahan ~4 detik**, tidak langsung bertukar dengan progress bar.
- Alert dasar tetap dikirim **seketika**; narasi menyusul sebagai pesan lanjutan.

Kalau komputer terasa berat, naikkan:

```env
PROCESS_EVERY=3
```

atau matikan VLM sementara:

```env
VLM_ENABLED=false
```

### Kenapa teks AI kadang belum muncul

Gemini 3.x butuh waktu ~17–25 detik untuk satu jawaban. Kalau kamu menekan **ESC** segera setelah snapshot, thread bisa mati sebelum narasi masuk.

Sekarang ada:

```env
VLM_THINKING_BUDGET=0
VLM_SHUTDOWN_WAIT=30
```

Artinya:

- thinking dimatikan supaya lebih cepat,
- setelah ESC, aplikasi **masih menunggu narasi maksimal 30 detik** sebelum benar-benar keluar.

Log yang harus muncul:

```text
[INFO] pipeline: [AI] Meminta narasi ke Gemini (background)...
[INFO] pipeline: Menunggu narasi VLM maksimal 30s sebelum keluar...
[INFO] pipeline: [AI] Seorang pria berpose metal.
[INFO] pipeline: Snapshot diperbarui dengan teks AI: outputs\...
```

Kalau ternyata tetap kosong, lihat apakah ada:

```text
[WARNING] ... mengembalikan teks kosong (finishReason=...)
```

Itu berarti jawaban model terpotong, bukan kode yang error.

## Penempatan elemen preview

- **REC** ada di **pojok kanan atas**, di header sebelum jam.
- **Panel AI** ada di **bawah sekali**.
- Saat snapshot + narasi masih diproses, preview menampilkan:

```text
sedang menunggu proses snapshot selesai
```

Teks loading ini **hanya di live preview**, tidak ikut tersimpan di snapshot. Begitu narasi selesai, loading hilang dan panel AI muncul di bawah.

## Screening berhenti saat AI menulis

Begitu alert 10 detik terpenuhi:

1. **Dwell/screening di-pause** — tidak ada snapshot kedua.
2. Loading berubah jadi progress bar persentase:
   ```text
   sedang menunggu proses snapshot selesai  45%
   ```
   Persentase berbasis estimasi `VLM_EXPECTED_SECONDS=20` (diecek sampai 95% sebelum hasil nyata masuk).
3. Saat narasi VLM selesai:
   ```text
   proses selesai
   ```
   tampil selama `VLM_DONE_DISPLAY_SECONDS=2`.
4. Snapshot di-update dengan banner + panel AI, lalu dwell di-reset → screening mulai lagi dari **detik 1**.

Jadi selama AI menulis, tidak ada deteksi/alert baru yang diproses. Cuma satu snapshot sampai banner summary AI terpasang.

## Cek apakah Gemini kena limit

Jalankan:

```bat
python tools\test_gemini.py
```

Alat ini **tidak pernah menampilkan API key**. Contoh hasil sehat:

```text
Models endpoint   : HTTP 200
Model tersedia    : True
Generate endpoint : HTTP 200 (17.2s)
KESIMPULAN        : Gemini AKTIF, bukan limit.
```

Kalau hasilnya:

```text
Generate endpoint : HTTP 429
Error status      : RESOURCE_EXHAUSTED
KESIMPULAN        : RATE LIMIT / QUOTA
```

berarti kuota free tier habis (bukan bug kode). Beberapa tes saat development juga ikut memakai kuota harian.

Pilihan:

1. Tunggu quota reset (cek menu **Rate Limit / Usage** di Google AI Studio; RPD biasanya reset tengah malam Pacific).
2. Buat project + API key baru dengan kuota free baru.
3. Aktifkan billing (berbayar) untuk kuota lebih besar.
4. **Paling cocok untuk tetap gratis:** pakai Ollama lokal:
   ```env
   VLM_PROVIDER=ollama
   VLM_MODEL=llava:7b
   ```
   lalu jalankan `ollama pull llava:7b`.

Saat 429, aplikasi tetap jalan: alert dasar + snapshot dikirim, hanya narasi AI yang dilewati. Log akan menampilkan:

```text
[ERROR] Gemini QUOTA/RATE LIMIT (429). Narasi dilewati, alert dasar tetap jalan.
```

## Konfigurasi aktif sekarang: Ollama

Karena kuota Gemini habis, `.env.webcam` sudah dialihkan ke:

```env
VLM_ENABLED=true
VLM_PROVIDER=ollama
VLM_MODEL=llava:7b
OLLAMA_HOST=http://localhost:11434
VLM_EXPECTED_SECONDS=35
VLM_SHUTDOWN_WAIT=60
```

Baris Gemini **sengaja dikomentari, tidak dihapus**:

```env
# GEMINI_API_KEY=...
```

Jadi kalau nanti mau balik ke Gemini, tinggal hapus tanda `#` dan ganti `VLM_PROVIDER=gemini`.

Ollama sudah terpasang (`0.40.19`) dan model `llava:7b` sudah diunduh. Cek kapan saja:

```bat
python tools\test_ollama.py
```

Contoh hasil:

```text
Model terpasang: 1 | model ini ada: True
POST /api/generate : HTTP 200 (4.9s)
KESIMPULAN: Ollama AKTIF.
```

Narasi gambar memang lebih lama (±32 detik), tapi **tanpa kuota harian**. Makanya progress bar diset 35 detik dan tungguan ESC 60 detik.
