# Migrasi `instagram_poc`

## Kondisi Saat Ini

`instagram_poc` masih mencampur beberapa concern:

- local web UI
- HTTP API
- state Playwright
- login/session handling
- ekstraksi data

## Target Mapping

### Sudah Dipisah

- browser session lifecycle
- candidate scanning
- preview extraction
- pagination / scroll helper

Semua logic di atas sekarang berada di `packages/python/instagram_scraper_core`.

### Pindah ke `services/instagram-worker`

- Playwright lifecycle
- Instagram login/session management
- candidate scanning / extraction logic
- pagination / scrolling automation

### Pindah ke `apps/api`

- public API untuk frontend
- job submission
- job status/result endpoint
- validasi request dan orchestration

### Dihapus dari worker

- serve `index.html`
- static asset serving
- UI state yang hanya relevan untuk POC lokal

## Rekomendasi Urutan

1. Ubah worker dari session endpoint menjadi job runner yang menerima payload kerja.
2. Simpan status/result job ke database.
3. Tambahkan API FastAPI untuk create/read job yang persist ke database.
4. Bangun dashboard React untuk menggantikan `webui/`.
5. Nonaktifkan POC UI setelah flow baru stabil.
