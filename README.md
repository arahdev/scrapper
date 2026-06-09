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
infra/
  compose/              Runtime composition lokal
docs/
  architecture.md       Boundary sistem target
  migration-instagram-poc.md
instagram_poc/          POC lama, belum dimigrasikan penuh
```

## Boundary

- `apps/web` hanya bicara ke `apps/api`
- `apps/api` menjadi entry point untuk auth, job management, dan result query
- `services/instagram-worker` fokus pada eksekusi scraping Instagram
- `packages/schemas` menyimpan kontrak data lintas aplikasi
- `packages/python/instagram_scraper_core` menyimpan logic scraping reusable

## Langkah Berikutnya

1. Pindahkan job execution dari mode session-driven ke mode queue/job runner di worker.
2. Simpan job, status, dan hasil ke PostgreSQL.
3. Tambahkan queue sederhana di antara `apps/api` dan `services/instagram-worker`.
4. Matikan legacy UI `instagram_poc/webui` setelah dashboard React siap.

## Run Lokal

Jalankan service dalam urutan ini:

1. `services/instagram-worker`
2. `apps/api`
3. `apps/web`

### Instagram Worker

```bash
cd services/instagram-worker
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
playwright install chromium
uvicorn app.main:app --host 0.0.0.0 --port 8010
```

### API

```bash
cd apps/api
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd apps/web
npm install
npm run dev
```

### Legacy POC

Untuk UI lama yang masih dipertahankan sementara:

```bash
cd instagram_poc
source venv/bin/activate
python web_app.py
```
