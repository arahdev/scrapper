# Target Architecture

## Tujuan

Project ini diarahkan menjadi dashboard analytics dengan beberapa collector/scraper service. Karena itu frontend, API, dan worker dipisah sejak awal walau tetap dalam satu monorepo.

## Komponen

### `apps/web`

- React + TypeScript + Vite
- Dashboard analytics
- Trigger job scraping
- Monitoring status job
- Menampilkan hasil agregasi

### `apps/api`

- FastAPI sebagai backend-for-frontend
- Auth, validasi request, orchestration, dan query result
- Satu pintu untuk semua service internal
- Detail auth login dan kontrol security ada di `docs/auth-security.md`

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
