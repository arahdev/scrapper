# AI Agent Coding Guide

Panduan ini berlaku untuk seluruh repository. Ikuti dokumen ini sebelum melakukan perubahan kode agar arsitektur tetap modular, maintainable, dan tidak direfactor ulang tanpa alasan kuat.

## Prinsip Utama

- Jangan ubah struktur root project. Struktur root `apps/`, `services/`, `packages/`, `infra/`, dan `docs/` sudah benar.
- Jangan rewrite dari nol.
- Jangan refactor area yang sudah modular hanya demi nama folder atau gaya pribadi.
- Jangan ubah endpoint, response, payload, env var, database schema, atau service flow tanpa alasan kuat dan migration/compatibility plan yang jelas.
- Pertahankan existing behavior sebagai default.
- Tambahkan atau update test/contract check saat menyentuh flow lintas layer.
- Jika perubahan berisiko, lakukan bertahap dan kecil.

## Boundary Arsitektur

### Frontend: `apps/web`

- Frontend hanya boleh memanggil `apps/api`, tidak langsung ke worker.
- API client berada di `apps/web/src/lib/api/`.
- Tipe API lintas UI berada di `apps/web/src/lib/api/types.ts`.
- Tambahkan endpoint client baru ke file domain yang sesuai:
  - `accounts.ts`
  - `targets.ts`
  - `extraction-configs.ts`
  - `pipeline.ts`
  - `lab.ts`
  - `jobs.ts`
  - `platforms.ts`
- `apps/web/src/lib/api.ts` adalah compatibility barrel. Jangan masukkan logic baru di sana.
- Page wrapper berada di `apps/web/src/pages/`.
- Hook workflow berada di `apps/web/src/hooks/`.
- Helper pure yang lintas page boleh berada di `apps/web/src/lib/`.
- Helper khusus lab berada di `apps/web/src/components/lab/`.

Area yang sudah cukup modular:

- `src/lib/api/*`
- `src/pages/*`
- `src/hooks/usePlatformBootstrap.ts`
- `src/hooks/usePipelineDashboard.ts`
- `src/hooks/usePlatformLab.ts`
- `src/components/lab/helpers.ts`
- `src/components/lab/types.ts`

Jangan refactor area tersebut lagi kecuali ada kebutuhan fungsional nyata.

Catatan penting:

- `App.tsx` dan `PlatformLab.tsx` masih dapat dipecah lebih lanjut jika frontend build tersedia dan perubahan bisa divalidasi.
- Jangan melakukan split UI besar tanpa `npm run build` yang berhasil.

### Backend API: `apps/api`

- Router di `app/routers/` adalah public HTTP API layer. Router boleh menangani HTTP exception mapping, tetapi business rule harus masuk service/domain module.
- Pydantic schema tetap di `app/schemas/`.
- External/internal HTTP clients berada di `app/clients/`.
- Raw SQL persistence berada di `app/repositories/`.
- Business/use-case logic berada di `app/services/`.
- Jangan import worker langsung dari router selain via `app.clients.worker_client`.
- Jangan taruh raw SQL baru di `app/services/`.

Struktur backend saat ini:

- `app/clients/worker_client.py`: komunikasi API ke worker.
- `app/repositories/*_repository.py`: SQL persistence.
- `app/services/accounts/sessions.py`: account/session use case.
- `app/services/content/schedule.py`: policy schedule/maturity content.
- `app/services/pipeline/validation.py`: validasi payload pipeline.
- `app/services/pipeline_orchestrator.py`: orchestration stage pipeline.
- `app/services/job_executor.py`: eksekusi satu job via worker.
- `app/services/extraction_profiles.py`: build extraction profile payload.

Area yang sudah cukup modular:

- `app/clients/`
- `app/repositories/`
- `app/services/accounts/`
- `app/services/content/`
- `app/services/pipeline/`
- `app/schemas/`
- `app/routers/health.py`
- `app/routers/platforms.py`
- `app/main.py`

Jangan mengembalikan file `*_store.py` ke `app/services/`.

### Instagram Worker: `services/instagram-worker`

- `app/main.py` hanya bootstrap FastAPI dan include router.
- Endpoint worker berada di `app/routers/`.
- Logic reusable worker berada di `app/services/`.
- Contract request/response worker berada di `app/contracts.py`.
- Runtime Playwright/session tetap di `auth_runtime.py`, `session_runtime.py`, dan shared scraper core.

Area yang sudah cukup modular:

- `app/routers/health.py`
- `app/routers/session.py`
- `app/routers/auth.py`
- `app/routers/jobs.py`
- `app/services/comment_scroll.py`
- `app/contracts.py`
- `app/main.py`

Jangan pindahkan Playwright extraction engine ke router.

## Kapan Boleh Refactor

Refactor hanya bila minimal satu kondisi terpenuhi:

- Ada duplikasi logic yang menyebabkan bug atau perubahan harus dilakukan di banyak tempat.
- File/module sudah mencampur HTTP, business rule, persistence, dan client call sekaligus.
- Ada kontrak lintas layer yang perlu dibuat eksplisit.
- Test/validation menunjukkan perubahan aman.
- Perubahan fitur baru akan sulit dilakukan tanpa memisahkan responsibility.

Jangan refactor bila:

- Hanya ingin mengganti nama file/folder.
- Hanya ingin membuat struktur lebih dalam tanpa mengurangi kompleksitas nyata.
- Area sudah punya boundary jelas.
- Belum ada cara validasi yang cukup untuk area berisiko.

## Contract Yang Harus Dijaga

Jangan breaking change untuk:

- Endpoint existing.
- Response JSON existing.
- Request payload existing.
- Query parameter existing.
- Env var existing.
- Alembic migration history.
- Database schema tanpa migration aman.
- Worker endpoint path seperti `/session/status`, `/jobs/execute`, `/auth/session/check`.
- Extraction mode: `post`, `caption`, `comment`.

Jika perubahan kontrak memang perlu, tambahkan compatibility layer atau migration aman dan dokumentasikan alasan.

## Validasi Wajib

Backend:

```bash
cd apps/api
.venv/bin/python -m unittest discover -s tests
```

Atau dari root:

```bash
apps/api/.venv/bin/python -m unittest discover -s apps/api/tests
```

Worker:

```bash
services/instagram-worker/.venv/bin/python -m py_compile \
  services/instagram-worker/app/main.py \
  services/instagram-worker/app/routers/health.py \
  services/instagram-worker/app/routers/session.py \
  services/instagram-worker/app/routers/jobs.py \
  services/instagram-worker/app/routers/auth.py \
  services/instagram-worker/app/services/comment_scroll.py
```

Frontend:

```bash
cd apps/web
npm run build
```

Jika frontend build gagal karena environment Node/WSL, jangan lakukan refactor UI besar. Laporkan blocker secara eksplisit.

## Test Guidance

- Contract/smoke tests backend berada di `apps/api/tests/`.
- Tambahkan test saat mengubah:
  - route registration,
  - pipeline validation,
  - content scheduling,
  - worker contract,
  - behavior lintas API-worker.
- Test tidak boleh membutuhkan DB atau worker hidup kecuali memang integration test eksplisit.

## File Besar Yang Masih Diterima

Beberapa file masih relatif besar tetapi sudah punya boundary jelas:

- `apps/api/app/repositories/content_repository.py`: SQL persistence content dan comment.
- `apps/api/app/services/pipeline_orchestrator.py`: pipeline use-case orchestration.
- `apps/web/src/App.tsx`: shell dan operational workspace rendering.
- `apps/web/src/components/PlatformLab.tsx`: interactive lab UI.
- `packages/python/instagram_scraper_core/.../browser_session.py`: shared extraction engine.

Jangan pecah file tersebut lagi kecuali ada validasi kuat dan manfaat langsung.

## Cara Menambah Fitur

Backend:

1. Tambah/ubah schema di `app/schemas/` jika kontrak berubah.
2. Tambah persistence SQL di `app/repositories/`.
3. Tambah business rule di `app/services/`.
4. Tambah endpoint tipis di `app/routers/`.
5. Tambah/update test di `apps/api/tests/`.

Frontend:

1. Tambah API function ke `src/lib/api/<domain>.ts`.
2. Tambah tipe ke `src/lib/api/types.ts` jika dipakai lintas UI.
3. Tambah stateful workflow ke `src/hooks/`.
4. Tambah page wrapper ke `src/pages/` bila level page.
5. Tambah component domain ke `src/components/<domain>/` bila reusable.

Worker:

1. Tambah contract di `app/contracts.py` bila perlu.
2. Tambah endpoint ke router domain.
3. Tambah logic ke `app/services/` atau shared scraper core sesuai boundary.
4. Jangan taruh extraction/browser logic langsung di router.

## Catatan Environment

Dalam environment terakhir, `npm run build` gagal karena Node/WSL:

```text
WSL 1 is not supported. Please upgrade to WSL 2 or above.
Could not determine Node.js install directory
```

Sebelum refactor frontend besar berikutnya, pastikan Node berjalan normal atau gunakan environment WSL2/native yang bisa menjalankan build.
