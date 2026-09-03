# Analytics Dashboard Monorepo

Monorepo ini disiapkan untuk dashboard analytics dengan frontend React, backend FastAPI, dan microservices Python untuk scraping/collection. `instagram_poc/` tetap dipertahankan sebagai referensi transisi menuju `services/instagram-worker/`.

## Struktur

```text
apps/
  web/                  React + Vite dashboard
  api/                  FastAPI gateway / backend-for-frontend
services/
  instagram-worker/     Worker Instagram berbasis Playwright
packages/
  schemas/              Shared JSON schema / contract
  python/
    instagram_scraper_core/
                        Shared Python browser session + extraction logic
deploy/
  compose/              Runtime composition lokal
  env/                  Environment file per service
docs/
  architecture.md       Boundary sistem target
  issue-detection.md    Flow issue detection, clustering, dan operasional
  migration-instagram-poc.md
instagram_poc/          POC lama, belum dimigrasikan penuh
../infra/               Shared PostgreSQL, Redis, dan network lintas aplikasi
```

## Boundary

- `apps/web` hanya bicara ke `apps/api`
- `apps/api` menjadi entry point untuk auth, job management, dan result query
- `services/instagram-worker` fokus pada eksekusi scraping Instagram
- `packages/schemas` menyimpan kontrak data lintas aplikasi
- `packages/python/instagram_scraper_core` menyimpan logic scraping reusable

## Dokumentasi Fitur

Dokumen yang saat ini paling relevan untuk operasi harian:

- `docs/architecture.md`
- `docs/crawling-flow-instagram.md`
- `docs/issue-detection.md`
- `docs/comment-enrichment.md`
- `docs/auth-security.md`

## Extraction Modes

Mode ekstraksi yang dipakai lintas frontend, API, worker, dan config database:

- `post`: discovery daftar post dari profile target
- `caption`: ekstraksi detail post / caption
- `comment`: ekstraksi comment post

Mode lama seperti `instagram_profile_posts`, `instagram_post_captions`, dan `generic`
sudah dimigrasikan ke penamaan yang lebih pendek lewat Alembic.

## Core Processing Rule

Untuk crawl/scroll otomatis Instagram, `Instagram Lab` dan `Running Jobs` harus berbagi core processing yang sama di worker service, bukan punya dua algoritma terpisah.

Prinsipnya:

- `services/instagram-worker/app/services/` adalah source of truth untuk loop scroll dan stop logic.
- `Instagram Lab` berfungsi sebagai test bench/interaktif wrapper.
- `Running Jobs` berfungsi sebagai orchestration wrapper dari API/pipeline.
- Perubahan perilaku crawl seperti `max_scroll`, target item, stagnation limit, delay, dan `scroll_plan` harus dilakukan di core worker service lalu dipakai ulang oleh kedua flow tersebut.

Catatan penting dari troubleshooting comment crawl:

- Jika `Instagram Lab` aman tetapi `Running Jobs` berhenti terlalu cepat dengan `reached_end`, prioritaskan audit timing/stabilization panel comment dan heuristik stop di core worker.
- Hindari memecah algoritma scroll Lab dan Running Jobs menjadi dua code path berbeda hanya untuk mengatasi kasus tersebut.
- Untuk Instagram comments, `comment_count` perlu dipahami sebagai total parent comment + reply, sehingga lebih aman diperlakukan sebagai target referensi daripada jaminan jumlah komentar unik yang pasti bisa tersimpan.

Dengan aturan ini, jika perilaku scraping diuji benar di Lab, implementasi yang sama dapat diterapkan ke Running Jobs tanpa membuat atau memelihara dua code path yang berbeda.

Aturan ini juga menjadi dasar untuk ekspansi multi-platform. Jika nanti ditambahkan worker seperti Threads atau Twitter, yang diduplikasi seharusnya hanya wrapper/platform adapter dan concern DOM atau session yang memang spesifik platform. Contract API, pola Lab vs Running Jobs, dan konsep core processing harus tetap seragam agar platform baru tidak mendorong backend kembali ke hardcode per platform.

## Langkah Berikutnya

1. Pindahkan job execution dari mode session-driven ke mode queue/job runner di worker.
2. Simpan job, status, dan hasil ke PostgreSQL.
3. Tambahkan queue sederhana di antara `apps/api` dan `services/instagram-worker`.
4. Matikan legacy UI `instagram_poc/webui` setelah dashboard React siap.

## Run Lokal

Untuk resource bersama seperti PostgreSQL dan Redis, jalankan dulu stack `infra/`.

Jalankan service dalam urutan ini:

1. `../infra`
2. `services/instagram-worker`
3. `apps/api`
4. `apps/web`

### Instagram Worker

```bash
cd services/instagram-worker
python3 -m venv .venv
source .venv/bin/activate 

python -m pip install --upgrade pip
python -m pip install -e .
python -m playwright install chromium

uvicorn app.main:app --host 0.0.0.0 --port 8010
```

Catatan: instruksi manual di README root ini sengaja memakai mode `single worker` untuk setup development yang sederhana. API tetap kompatibel dengan mode ini. Konfigurasi `multi-worker` hanya diperlukan untuk deployment atau simulasi beban yang lebih production-like, dan didokumentasikan di `deploy/README.md`.

### API

Install dependency dan jalankan migration:

```bash
cd apps/api
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -e .

alembic upgrade head
or ./.venv/bin/alembic upgrade head
```

Dependency `issue_detection` tidak ikut install default karena membutuhkan embedding stack yang besar. Jika ingin menjalankan task embedding/issue detection di development CPU-only, install Torch CPU lebih dulu lalu extra feature:

```bash
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[issue-detection]" -c constraints.issue-detection-cpu.txt
```

Catatan: langkah manual ini hanya diperlukan untuk setup `venv` lokal. Image Docker `apps/api` di `deploy/compose` sudah meng-install dependency embedding CPU yang sama saat build, sehingga `api`, `celery-worker`, dan `celery-beat` siap menjalankan issue detection tanpa install tambahan di dalam container.

Dokumentasi flow, tabel, env, dan mode backfill untuk feature ini ada di `docs/issue-detection.md`.
Dokumentasi Job 6 comment enrichment ada di `docs/comment-enrichment.md`.
Dokumentasi GeoNormalizer standalone dan batch evaluator read-only ada di `docs/geo-normalizer.md`.

#### Test Issue Detection

Untuk test lokal issue detection, pakai virtualenv API yang sudah ada dan set env minimal yang dibutuhkan `Settings`. Di environment ini `pytest` belum tentu terpasang, jadi command paling aman adalah `unittest`:

```bash
cd apps/api
env AUTH_JWT_SECRET=test-secret-for-issue-detection-unit-tests \
  API_CORS_ALLOWED_ORIGINS=http://localhost:3000 \
  .venv/bin/python -m unittest tests.test_issue_detection
```

Untuk verifikasi cepat perubahan flow reuse/merge issue tanpa menjalankan seluruh file test:

```bash
cd apps/api
env AUTH_JWT_SECRET=test-secret-for-issue-detection-unit-tests \
  API_CORS_ALLOWED_ORIGINS=http://localhost:3000 \
  .venv/bin/python -m unittest \
  tests.test_issue_detection.IssueDetectionMathTests.test_cluster_match_rejects_related_hut_ri_context_for_existing_paskibraka \
  tests.test_issue_detection.IssueDetectionMathTests.test_cluster_match_reuses_same_parent_earthquake_update \
  tests.test_issue_detection.IssueDetectionServiceTests.test_generate_cluster_creates_new_issue_when_existing_match_is_only_related_context \
  tests.test_issue_detection.IssueDetectionServiceTests.test_generate_cluster_reuses_existing_issue_but_rescores_members_against_target_issue \
  tests.test_issue_detection.IssueDetectionServiceTests.test_generate_cluster_reopens_recent_closed_issue
```

Jika menjalankan dari root monorepo, gunakan path interpreter `apps/api/.venv/bin/python` dan nama modul `apps.api.tests.test_issue_detection`.

Jalankan FastAPI di terminal pertama:

```bash
cd apps/api
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Jalankan Celery worker di terminal kedua:

```bash
cd apps/api
source .venv/bin/activate
celery -A app.celery_app.celery_app worker --loglevel=INFO --concurrency=1
```

Jalankan Celery beat di terminal ketiga jika ingin auto pipeline scheduler aktif:

```bash
cd apps/api
source .venv/bin/activate
celery -A app.celery_app.celery_app beat --loglevel=INFO
```

`alembic` akan membaca `DATABASE_URL` dari environment atau `apps/api/.env`, jadi migration bisa dijalankan tanpa perlu import konfigurasi aplikasi.
Scheduler auto pipeline sekarang dijalankan lewat `celery beat`, sedangkan eksekusi pipeline background dan content enrichment dijalankan lewat `celery worker`. Keduanya memakai Redis broker/backend dengan prefix key per project.

Konfigurasi jadwal auto pipeline:

- `SCHEDULE_MODE=interval` mempertahankan behavior existing: scheduler menjalankan auto pipeline setiap `PIPELINE_AUTO_INTERVAL_HOURS`, default `6` jam.
- `SCHEDULE_MODE=fixed_time` menjalankan auto pipeline pada daftar jam harian di `SCHEDULE_FIXED_TIMES`, contoh `09:00,12:00,15:00,18:00`.
- Env di atas adalah default awal/fallback. Setelah aplikasi berjalan, jadwal bisa diubah dari halaman `Running Jobs` lewat tombol schedule pada panel `Pipeline Status`; perubahan disimpan per platform di database.
- Fixed time memakai timezone aplikasi dari `CELERY_TIMEZONE` dan menghitung slot berikutnya secara strict setelah waktu run terakhir, sehingga satu slot jam tidak diklaim dua kali oleh poll scheduler yang sama.
- `PIPELINE_SCHEDULER_POLL_SECONDS` tetap hanya mengatur seberapa sering Celery beat mengecek apakah jadwal sudah due.

Konfigurasi content maturity:

- `CONTENT_MATURE_HOURS=2` adalah default/fallback env untuk masa tunggu konten baru sebelum eligible diproses Job 2/Job 3.
- Nilai runtime dapat diubah tanpa restart dari halaman `Admin Settings`; backend menyimpan `content_mature_hours` di tabel `app_settings`.
- Validasi nilai maturity adalah `1` sampai `24` jam, dan pipeline membaca nilai terbaru dari database saat memilih/menjadwalkan content due.

Catatan manual run:

- `uvicorn app.main:app --host 0.0.0.0 --port 8000` hanya menjalankan API HTTP.
- Endpoint `POST /content-enrichment/run` sekarang hanya memasukkan task ke queue.
- Proses content enrichment sebenarnya berjalan di `celery worker`, jadi log seperti `Content enrichment run started`, request/response LLM, dan `batch saved` muncul di terminal Celery worker.
- Jika Celery worker tidak jalan, task akan masuk queue Redis tetapi tidak diproses.

### Frontend

```bash
cd apps/web
npm install
npm run dev
```

Frontend sekarang sudah disiapkan untuk fondasi `Tailwind CSS + shadcn/ui` style components. Setelah pull perubahan terbaru, jalankan `npm install` lagi di `apps/web` untuk mengunduh dependency baru sebelum `npm run dev`.

### Portal
```bash
cd apps/portal
python3 -m http.server 4173
```

### Legacy POC

Untuk UI lama yang masih dipertahankan sementara:

```bash
cd instagram_poc
source venv/bin/activate
python web_app.py
```
