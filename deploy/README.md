# Deployment Layout

Deployment assets live under `deploy/` as the primary home for Compose-based runtime setup.

## Files

- `compose/docker-compose.yml`: shared multi-service stack
- `compose/docker-compose.dev.yml`: development override
- `compose/docker-compose.prod.yml`: production web override
- `env/api.env`: backend API runtime variables
- `env/web.env`: frontend runtime variables
- `env/portal.env`: public portal runtime variables
- `env/instagram-worker.env`: Instagram worker runtime variables
- `celery-worker` dan `celery-beat` memakai `env/api.env` yang sama dengan API
- stack ini mencontohkan pool `instagram-worker-1` dan `instagram-worker-2` dari codebase yang sama

PostgreSQL lokal sudah dipindahkan ke stack `infra/`, jadi `scraping_data` sekarang hanya
memakai database shared melalui external Docker network `infra_shared_network`.
MinIO juga disediakan dari stack `infra/` untuk menyimpan salinan media Instagram dari Job 1 sebelum URL CDN kedaluwarsa.

## Usage

Start infra first:

```bash
cd ../infra
docker compose \
  -f compose/docker-compose.yml \
  -f compose/docker-compose.dev.yml \
  up -d
```

Development:

```bash
cd ../scraping_data
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.dev.yml \
  up --build -d
```

Production-like:

```bash
cd ../scraping_data
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  up --build -d
```

Run database migration after the API container is up:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  exec api alembic upgrade head
```

For production-like runs, copy each `*.env.example` into the matching `*.env` file and replace secrets or hostnames before starting the stack.

Database host for app services should point to `infra-postgres`, for example:

```env
DATABASE_URL=postgresql://scraping_data_user:replace-with-a-strong-password@infra-postgres:5432/scraping_data
REDIS_URL=redis://infra-redis:6379/0
REDIS_KEY_PREFIX=scraping_data:
MEDIA_USE_MINIO=true
MINIO_ENDPOINT=infra-minio:9000
MINIO_BUCKET=scraping-data
INSTAGRAM_WORKER_URL=http://instagram-worker-1:8010
INSTAGRAM_WORKER_URLS=http://instagram-worker-1:8010,http://instagram-worker-2:8010
CELERY_WORKER_CONCURRENCY=2
```

The `web` service now builds static assets with `npm run build` and serves them with Nginx. Runtime API URL is injected from `deploy/env/web.env`, so you can change `VITE_API_BASE_URL` without rebuilding application code.

The `portal` service serves the public landing page and authenticated analytics portal. It proxies browser calls from `/api/*` to the backend API service and injects `PORTAL_API_BASE_URL` plus `GOOGLE_OAUTH_CLIENT_ID` into `env-config.js` at container start.

Image `apps/api` pada stack Compose juga sudah meng-install dependency CPU untuk issue detection saat build, termasuk `torch` CPU dan extra `.[issue-detection]`. Artinya `api`, `celery-worker`, dan `celery-beat` tidak memerlukan langkah install manual tambahan di dalam container untuk menjalankan pipeline embedding.

Untuk flow operasional issue detection, mode backfill, dan daftar environment variable yang dipakai pipeline ini, lihat `docs/issue-detection.md`.

Auto pipeline scheduler tidak lagi berjalan di dalam proses FastAPI. Sekarang:

- `celery-worker` memproses full pipeline background dan task pipeline lain
- `celery-beat` memicu pengecekan scheduled auto pipeline secara periodik
- `SCHEDULE_MODE=interval` adalah default dan memakai `PIPELINE_AUTO_INTERVAL_HOURS` untuk cadence existing, misalnya setiap 6 jam
- `SCHEDULE_MODE=fixed_time` memakai `SCHEDULE_FIXED_TIMES` untuk beberapa jam eksekusi harian, misalnya `09:00,12:00,15:00,18:00`
- Env schedule hanya menjadi default awal/fallback. Operator bisa mengubah jadwal dari halaman `Running Jobs` lewat tombol schedule di panel `Pipeline Status`, tanpa edit env atau restart service
- Fixed time dihitung dengan timezone aplikasi dari `CELERY_TIMEZONE`; scheduler menyimpan `next_scheduled_run_at` berikutnya setelah claim agar satu slot jam tidak dieksekusi dua kali
- `CONTENT_MATURE_HOURS=2` adalah default/fallback masa tunggu konten baru; runtime bisa diubah dari halaman `Admin Settings` tanpa edit env atau restart service
- Redis infra dipakai bersama, tetapi semua broker/result key scraping dibedakan dengan `REDIS_KEY_PREFIX`
- MinIO infra dipakai bersama saat `MEDIA_USE_MINIO=true`, sedangkan media Job 1 disimpan di bucket `MINIO_BUCKET` dengan prefix object per platform/target/shortcode
- `instagram-worker-1` bertindak sebagai worker utama untuk flow interaktif seperti auth/lab/session
- job crawling batch dipilih dan dibagi ke pool `INSTAGRAM_WORKER_URLS`, sehingga target bisa berjalan paralel selama Celery concurrency dan jumlah worker mencukupi
- kedua worker berbagi volume `/app/storage`, jadi login social account cukup sekali dan file session account yang tersimpan bisa dipakai oleh worker lain
- `CELERY_WORKER_CONCURRENCY` dipakai untuk mengatur jumlah task Celery yang boleh berjalan paralel tanpa mengubah file Compose

Scaling notes:

- Menambah worker Instagram berikutnya tidak butuh perubahan backend/frontend besar. Biasanya cukup duplikasi service worker di Compose, beri `WORKER_NAME` unik, lalu tambahkan URL-nya ke `INSTAGRAM_WORKER_URLS`.
- `INSTAGRAM_WORKER_URL` tetap menunjuk worker utama untuk flow interaktif.
- `INSTAGRAM_WORKER_URLS` adalah seluruh pool worker yang boleh dipakai job batch.
- Naikkan `CELERY_WORKER_CONCURRENCY` jika ingin Celery bisa mengeksekusi lebih banyak target paralel, tetapi tetap sesuaikan dengan jumlah worker Instagram dan resource host.

Security notes:

- `AUTH_JWT_SECRET` must be replaced before the API starts. Placeholder secrets now fail fast at startup.
- `TOTP_ENCRYPTION_KEY` must be set to a stable random secret before running TOTP setup or migration. Do not rotate it casually because existing Authenticator enrollments depend on it.
- Generate `TOTP_ENCRYPTION_KEY` with `openssl rand -base64 32`, then store that exact value in the runtime env.
- `API_CORS_ALLOWED_ORIGINS` must list explicit frontend origins, including `https://app.socialintelligence.my.id` for the operational frontend. Wildcard `*` is rejected.
- Google Sign-In requires `GOOGLE_OAUTH_CLIENT_ID` on both `api` and `portal`.
- Access and refresh tokens are issued via `HttpOnly` cookie settings controlled by `AUTH_ACCESS_COOKIE_*` and `AUTH_REFRESH_COOKIE_*`.
- Login throttling is controlled by `AUTH_LOGIN_MAX_FAILURES`, `AUTH_LOGIN_WINDOW_MINUTES`, and `AUTH_LOGIN_LOCKOUT_MINUTES`.
