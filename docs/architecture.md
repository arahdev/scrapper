# Target Architecture

## Tujuan

Project ini diarahkan menjadi dashboard analytics dengan beberapa collector/scraper service. Karena itu frontend, API, dan worker dipisah sejak awal walau tetap dalam satu monorepo.

## Komponen

### `apps/web`

- React + TypeScript + Vite
- Operational console
- Trigger job scraping
- Monitoring status job
- Menampilkan hasil agregasi

### `apps/portal`

- React + TypeScript + Vite
- Ant Design + ECharts
- Static assets served by Nginx
- Public landing page
- Google Login
- Authenticated analytics portal
- Detail route, env, deploy, dan troubleshooting ada di `docs/portal.md`

### `apps/api`

- FastAPI sebagai backend-for-frontend
- Auth, validasi request, orchestration, dan query result
- Satu pintu untuk semua service internal
- Detail auth login dan kontrol security ada di `docs/auth-security.md`
- Menjalankan orchestration `content_enrichment` dan `issue_detection` melalui Celery task

### `services/instagram-worker`

- Menjalankan Playwright untuk scraping Instagram
- Menangani login session, retry, dan ekstraksi
- Tidak serve UI

### `packages/python/instagram_scraper_core`

- Shared module untuk browser session dan extraction flow
- Dipakai sementara oleh legacy POC dan worker baru
- Menjadi titik transisi agar logic scraping tidak terkunci di `web_app.py`

### `packages/schemas`

- Kontrak data yang dipakai lintas aplikasi
- Sumber schema untuk request/response/status job

## Database Documentation

Daftar tabel aktif, fungsi tiap tabel, data utama, relasi penting, dan catatan operasional untuk database manager ada di `docs/database-dictionary.md`.

## Data Flow

1. Frontend mengirim request pembuatan job ke API.
2. API menyimpan job dan meneruskan job ke worker.
3. Worker menjalankan scraping lalu menyimpan status/result.
4. Frontend membaca status/result dari API.

## Prinsip

- Frontend tidak pernah memanggil worker secara langsung.
- Worker tidak punya tanggung jawab rendering HTML.
- Semua contract antarlayer harus eksplisit.
- POC yang masih ada dipakai hanya sebagai sumber migrasi, bukan target arsitektur akhir.
- Shared scraper core boleh dipakai lintas service, tapi tidak boleh memuat logic HTTP/UI.

## Backend Modular API

Untuk `apps/api`, arsitektur yang sedang dituju adalah feature-first dengan boundary layer yang tetap jelas.

### Source of truth

- Domain baru diletakkan di `apps/api/app/features/<domain>/`
- Pola minimal per domain:
  - `router.py`
  - `service.py`
  - `repository.py`
  - `schemas.py`
- Bila dibutuhkan, domain boleh punya file tambahan seperti:
  - `dependencies.py`
  - `security.py`
  - `errors.py`
  - `helpers.py`
  - `auth_actions.py`
  - `session_actions.py`

### Shared primitives

- Schema atau primitive lintas domain diletakkan di `apps/api/app/features/shared/`
- Contoh saat ini:
  - `response.py`
  - `platforms.py`
  - `extraction_fields.py`

### Compatibility facade

- `apps/api/app/schemas/*` dipertahankan flat sebagai facade kompatibilitas
- `apps/api/app/routers/*` dipertahankan untuk wrapper transisi bila masih ada import lama
- `apps/api/app/services/*` tertentu juga bisa menjadi facade transisi bila test atau modul lama masih mengimpor path tersebut

Aturan praktis:

- Kode internal baru sebaiknya import dari `app.features.<domain>.*` atau `app.features.shared.*`
- Jangan menambah logic baru ke facade compatibility
- Hapus facade lama hanya setelah semua referensi internal dan test sudah pindah

### Layering

- `router.py`: HTTP layer, request/response mapping, dependency injection, exception mapping
- `service.py`: business/use-case orchestration
- `repository.py` di feature: domain barrel menuju persistence yang relevan
- `app/repositories/*`: raw SQL dan persistence implementation
- `app/clients/*`: integrasi HTTP/service eksternal

### Feature Operasional Saat Ini

Selain pipeline crawling, `apps/api` saat ini juga memiliki dua flow analitik operasional yang penting:

- `content_enrichment`
- `issue_detection`

`content_enrichment` berjalan sebagai workflow LLM manual dan sebagai `Job 4` global setelah pipeline crawling cycle selesai. Detail trigger cycle, kandidat global, batch penuh 30, dan progress Job 4 dijelaskan di `docs/content-enrichment.md`.

`issue_detection` berjalan sepenuhnya di dalam boundary API/Celery yang sama, tidak memakai microservice tambahan. Detail flow, tabel, environment variable, dan mode backfill dijelaskan di `docs/issue-detection.md`.
