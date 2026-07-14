# AI Agent Coding Guide

Instruksi ini berlaku untuk seluruh repository. Tujuannya: hemat konteks, langsung pada tugas, dan menjaga arsitektur yang sudah ada.

## Mode Kerja Agent

- Kerjakan request secara scoped. Baca file yang relevan saja; jangan eksplorasi repo luas tanpa kebutuhan nyata.
- Pertahankan existing behavior sebagai default.
- Jangan rewrite dari nol, jangan ubah struktur root, dan jangan refactor karena preferensi gaya.
- Jangan ubah endpoint, response, payload, env var, schema DB, atau service flow tanpa alasan kuat, compatibility plan, dan validasi.
- Jika perubahan berisiko, lakukan kecil dan bertahap.
- Tambah/update test saat menyentuh flow lintas layer atau kontrak publik.

## Struktur Root

Root project tetap:

- `apps/`
- `services/`
- `packages/`
- `deploy/`
- `docs/`

Jangan pindahkan atau rename struktur root tersebut.

## Boundary Arsitektur

### Frontend: `apps/web`

- Frontend hanya memanggil `apps/api`, tidak langsung ke worker.
- API client: `apps/web/src/lib/api/`.
- Shared API types: `apps/web/src/lib/api/types.ts`.
- Domain API client baru masuk file domain yang sesuai: `accounts.ts`, `targets.ts`, `extraction-configs.ts`, `pipeline.ts`, `lab.ts`, `jobs.ts`, `platforms.ts`.
- `apps/web/src/lib/api.ts` hanya compatibility barrel; jangan tambah logic baru di sana.
- Page wrapper: `apps/web/src/pages/`.
- Workflow hooks: `apps/web/src/hooks/`.
- Helper lintas page: `apps/web/src/lib/`.
- Helper khusus lab: `apps/web/src/components/lab/`.

Area yang sudah modular dan tidak perlu dipecah tanpa kebutuhan fungsional:

- `src/lib/api/*`
- `src/pages/*`
- `src/hooks/usePlatformBootstrap.ts`
- `src/hooks/usePipelineDashboard.ts`
- `src/hooks/usePlatformLab.ts`
- `src/components/lab/helpers.ts`
- `src/components/lab/types.ts`

Catatan: `App.tsx` dan `PlatformLab.tsx` boleh dipecah hanya bila ada manfaat langsung dan `npm run build` bisa divalidasi.

### Backend API: `apps/api`

- Router di `app/routers/` hanya HTTP API layer dan exception mapping.
- Business/use-case logic: `app/services/`.
- Pydantic schema: `app/schemas/`.
- HTTP clients: `app/clients/`.
- Raw SQL persistence: `app/repositories/`.
- Router tidak boleh import worker langsung kecuali via `app.clients.worker_client`.
- Jangan taruh raw SQL baru di `app/services/`.
- Jangan mengembalikan file `*_store.py` ke `app/services/`.

Area backend yang sudah modular:

- `app/clients/`
- `app/repositories/`
- `app/services/accounts/`
- `app/services/content/`
- `app/services/pipeline/`
- `app/schemas/`
- `app/routers/health.py`
- `app/routers/platforms.py`
- `app/main.py`

Catatan modular backend terbaru:

- Source of truth domain baru berada di `app/features/<domain>/`.
- Pola default feature: `router.py`, `service.py`, `repository.py`, `schemas.py`.
- Jika domain butuh concern tambahan, boleh tambah file spesifik seperti `dependencies.py`, `security.py`, `helpers.py`, `auth_actions.py`, `session_actions.py`, atau `errors.py`, tetapi tetap dalam folder feature yang sama.
- Shared schema lintas domain berada di `app/features/shared/`.
- `app/schemas/*` sekarang diperlakukan sebagai compatibility facade. Untuk kode internal baru, utamakan import langsung dari `app.features.<domain>.schemas` atau `app.features.shared.*`.
- `app/routers/*` yang hanya berisi `from app.features... import router` diperlakukan sebagai compatibility facade. Untuk registration baru di `app/main.py`, utamakan import langsung dari `app.features.<domain>.router`.
- `app/services/*` lama yang hanya me-reexport logic feature diperlakukan sebagai compatibility facade. Jangan tambah business logic baru ke facade tersebut.
- `app/repositories/*` tetap menjadi rumah SQL/raw persistence. `app/features/<domain>/repository.py` berfungsi sebagai domain barrel menuju repository shared yang relevan, bukan tempat menaruh SQL baru.
- Jika menambah module backend baru, hindari langsung membuat facade baru di `app/schemas/*` atau `app/routers/*` kecuali memang dibutuhkan untuk compatibility bertahap.
- Sebelum menghapus facade lama, pastikan seluruh import internal, test, dan patch path sudah pindah ke jalur `app.features.*` atau `app.features.shared.*`.

### Instagram Worker: `services/instagram-worker`

- `app/main.py` hanya bootstrap FastAPI dan include router.
- Endpoint worker: `app/routers/`.
- Logic reusable: `app/services/`.
- Contract request/response: `app/contracts.py`.
- Runtime Playwright/session tetap di `auth_runtime.py`, `session_runtime.py`, dan shared scraper core.
- Jangan pindahkan extraction/browser logic ke router.
- Untuk flow crawl/scroll otomatis, Instagram Lab dan Running Jobs wajib memakai core processing yang sama di worker service. Jangan buat dua implementasi loop scroll atau stop logic yang berbeda untuk Lab vs job execution.
- Wrapper boleh berbeda sesuai konteks:
  - Lab: preview/interaksi manual.
  - Running Jobs: orchestration pipeline, persistence, dan scheduling.
- Yang harus tetap satu source of truth:
  - algoritma auto-scroll post/comment,
  - stop condition (`max_scroll`, stagnation, target item),
  - delay handling,
  - payload/output inti seperti `raw_rows` dan `scroll_plan`.
- Jika perlu menambah behavior crawl baru, utamakan perubahan di `services/instagram-worker/app/services/` lalu panggil ulang dari Lab dan Running Jobs. Jangan lebih dulu copy-paste logic ke frontend, router, atau orchestrator.
- Arah arsitektur jangka panjang adalah multi-platform. Saat nanti membuat worker baru seperti Threads atau Twitter, gunakan pola worker Instagram sebagai template boundary, tetapi tetap jaga agar contract API, flow Lab vs Running Jobs, dan konsep core processing tetap seragam lintas platform.
- Saat menambah behavior baru di Instagram, pertimbangkan apakah contract dan naming-nya masih masuk akal untuk dipakai ulang oleh platform lain. Hindari keputusan yang membuat backend API atau orchestration terkunci ke Instagram saja.

Area worker yang sudah modular:

- `app/routers/health.py`
- `app/routers/session.py`
- `app/routers/auth.py`
- `app/routers/jobs.py`
- `app/services/comment_scroll.py`
- `app/services/post_scroll.py`
- `app/services/auto_scroll.py`
- `app/contracts.py`
- `app/main.py`

## Refactor Policy

Refactor hanya bila ada kebutuhan nyata:

- Duplikasi logic menyebabkan bug atau perubahan harus diulang di banyak tempat.
- Satu module mencampur HTTP, business rule, persistence, dan client call.
- Kontrak lintas layer perlu dibuat eksplisit.
- Fitur baru sulit ditambahkan tanpa pemisahan responsibility.
- Ada test/validasi yang cukup untuk area berisiko.

Jangan refactor bila hanya rename, membuat folder lebih dalam, atau area sudah punya boundary jelas.

Untuk migrasi modular backend, urutan refactor yang diutamakan:

- Pindahkan source of truth ke `app/features/<domain>/`.
- Pertahankan facade lama di `app/routers/*`, `app/schemas/*`, atau `app/services/*` bila masih ada referensi.
- Bersihkan import internal ke `app.features.*` dan `app.features.shared.*` terlebih dahulu.
- Hapus facade lama hanya setelah referensinya benar-benar nol dan validasi backend tetap hijau.

## Kontrak Yang Harus Dijaga

Jangan breaking change untuk:

- Endpoint existing.
- Response JSON existing.
- Request payload existing.
- Query parameter existing.
- Env var existing.
- Alembic migration history.
- Database schema tanpa migration aman.
- Worker endpoint seperti `/session/status`, `/jobs/execute`, `/auth/session/check`.
- Extraction mode: `post`, `caption`, `comment`, `profile`.

Jika kontrak harus berubah, tambahkan compatibility layer atau migration aman dan dokumentasikan alasannya.

## Validasi

Jalankan validasi yang sesuai dengan area yang diubah.

Backend:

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

Jika frontend build gagal karena Node/WSL, laporkan blocker. Jangan lakukan refactor UI besar tanpa build yang berhasil.

## Test Guidance

- Contract/smoke tests backend berada di `apps/api/tests/`.
- Tambah test saat mengubah route registration, pipeline validation, content scheduling, worker contract, atau behavior lintas API-worker.
- Test tidak boleh membutuhkan DB atau worker hidup kecuali memang integration test eksplisit.

## File Besar Yang Masih Diterima

File berikut boleh tetap besar selama boundary-nya jelas:

- `apps/api/app/repositories/content_repository.py`
- `apps/api/app/services/pipeline_orchestrator.py`
- `apps/web/src/App.tsx`
- `apps/web/src/components/PlatformLab.tsx`
- `packages/python/instagram_scraper_core/.../browser_session.py`

Jangan pecah file tersebut tanpa manfaat langsung dan validasi kuat.

## Cara Menambah Fitur

Backend: schema di `app/schemas/`, SQL di `app/repositories/`, business rule di `app/services/`, endpoint tipis di `app/routers/`, test di `apps/api/tests/`.

Frontend: API function di `src/lib/api/<domain>.ts`, shared type di `types.ts`, workflow state di `src/hooks/`, page wrapper di `src/pages/`, component reusable di `src/components/<domain>/`.

Worker: contract di `app/contracts.py`, endpoint di router domain, logic di `app/services/` atau shared scraper core.

## Catatan Environment

Environment terakhir mencatat `npm run build` gagal karena Node/WSL:

```text
WSL 1 is not supported. Please upgrade to WSL 2 or above.
Could not determine Node.js install directory
```

Gunakan WSL2/native sebelum refactor frontend besar.
