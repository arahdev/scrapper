# AI Agent Coding Guide

Instruksi ini berlaku untuk seluruh repository. Tujuannya: hemat konteks, langsung pada tugas, menjaga arsitektur yang sudah ada, dan mencegah akumulasi logic menjadi god module.

## Mode Kerja Agent

- Kerjakan request secara scoped. Baca file yang relevan saja; jangan eksplorasi repo luas tanpa kebutuhan nyata.
- Pertahankan existing behavior sebagai default.
- Jangan rewrite dari nol, jangan ubah struktur root, dan jangan refactor karena preferensi gaya.
- Jangan ubah endpoint, response, payload, env var, schema DB, atau service flow tanpa alasan kuat, compatibility plan, dan validasi.
- Jika perubahan berisiko, lakukan kecil dan bertahap.
- Tambah/update test saat menyentuh flow lintas layer atau kontrak publik.
- Sebelum membuat module baru, memindahkan public function, mengubah business rule, atau membuat shared abstraction, lakukan targeted repository-wide search untuk:
  - caller/import existing,
  - implementasi serupa,
  - duplicate business rule,
  - module/domain yang sebenarnya sudah menjadi source of truth.

Scoped reading bukan berarti boleh mengabaikan dependency/caller yang terdampak.

## Struktur Root

Root project tetap:

- `apps/`
- `services/`
- `packages/`
- `deploy/`
- `docs/`

Jangan pindahkan atau rename struktur root tersebut.

---

# Architecture Guardrails

## No God Modules

Satu file handwritten source code harus memiliki satu responsibility utama atau sekumpulan responsibility yang sangat erat hubungannya.

Jangan mencampur banyak concern independen hanya karena masih berada dalam feature/domain yang sama.

Contoh concern yang biasanya harus dipisah bila sudah kompleks:

- pipeline/orchestration,
- business/domain rules,
- persistence/repository,
- LLM/provider integration,
- retry/error recovery,
- embeddings/vector search,
- clustering,
- matching,
- assignment,
- merge/reconciliation,
- lifecycle,
- metrics/scoring,
- visualization,
- parsing/serialization.

Existing oversized file adalah legacy hotspot, bukan pola yang harus diikuti.

## File Size Guardrails

Line count adalah warning signal, bukan hard architecture rule.

Untuk handwritten source file:

- `< 400 lines`: umumnya sehat.
- `400-600 lines`: review cohesion sebelum menambah logic besar.
- `600-800 lines`: strongly prefer extraction sebelum menambah responsibility baru.
- `> 800 lines`: anggap sebagai architectural hotspot. Jangan menambah major responsibility tanpa mengevaluasi split terlebih dahulu.

Pengecualian dapat berlaku untuk:

- generated code,
- migration,
- vendored code,
- large declarative schema/data,
- file yang tetap cohesive dan splitting justru menurunkan readability.

Large cohesive module != god module.

Masalah utama bukan sekadar jumlah baris, tetapi jumlah responsibility dan coupling.

## Function Size Guardrails

- Function di atas ~80-100 lines perlu direview untuk extraction.
- Function di atas ~150 lines perlu justification kuat.
- Deep nesting, banyak side effect, atau banyak keputusan bisnis adalah sinyal refactor yang lebih kuat daripada line count.

Extract business operation yang bermakna, bukan helper arbitrer 5 baris.

Good:

```text
evaluate_issue_merge
score_cluster_members
generate_issue_metadata
persist_assignments
update_lifecycle
```

Avoid:

```text
helper1
do_stuff
misc_utils
process_data
```

## Jangan Membuat Dumping-Ground Module Baru

Jangan menyelesaikan god module dengan memindahkan logic ke:

```text
utils.py
helpers.py
common.py
manager.py
service_v2.py
service_new.py
service_refactored.py
```

Gunakan nama module berdasarkan responsibility/domain, misalnya:

```text
event_identity.py
temporal_identity.py
cluster_quality.py
matching.py
merge.py
reconciliation.py
llm_retry.py
visualization.py
```

`helpers.py` hanya boleh dipakai jika isinya kecil dan benar-benar cohesive.

## One Canonical Business Rule

Business rule penting harus memiliki satu source of truth.

Jangan duplicate logic untuk:

- identity decision,
- temporal compatibility,
- merge decision,
- lifecycle transition,
- assignment threshold,
- scoring formula,
- normalization.

Workflow yang berbeda boleh memiliki orchestration policy berbeda, tetapi shared semantic rule harus tetap canonical.

## Separate Policy From Persistence

Prefer:

```text
evaluate decision
      ↓
persist decision
```

daripada mencampur persistence side effect di setiap branch business rule.

Repository tetap menjadi boundary persistence.

Jangan diam-diam mengubah:

- transaction boundary,
- commit/flush timing,
- locking,
- audit/history behavior,
- assignment overwrite behavior,
- merge survivor/source semantics.

Persistence redesign harus menjadi explicit task.

## Dependency Direction

Prefer:

```text
router / task
      ↓
service facade / pipeline
      ↓
domain services
      ↓
domain rules + repository/infrastructure
```

Avoid circular dependency seperti:

```text
generation → merge → matching → generation
```

Jika refactor menghasilkan circular import, evaluasi ulang domain boundary. Jangan menjadikan local/runtime import sebagai solusi default.

---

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
- Pydantic schema: `app/schemas/`.
- HTTP clients: `app/clients/`.
- Raw SQL persistence: `app/repositories/`.
- Router tidak boleh import worker langsung kecuali via `app.clients.worker_client`.
- Jangan taruh raw SQL baru di service/domain module.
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

### Backend Feature Architecture

Source of truth domain baru berada di:

```text
app/features/<domain>/
```

Untuk **domain sederhana**, pola minimal berikut boleh digunakan:

```text
router.py
service.py
repository.py
schemas.py
```

Tetapi pola ini **bukan kewajiban untuk domain kompleks**.

Jika domain sudah memiliki beberapa concern independen, jangan memaksa seluruh business logic masuk ke `service.py`.

Tambahkan module spesifik berdasarkan responsibility, misalnya:

```text
pipeline.py
matching.py
assignment.py
merge.py
reconciliation.py
event_identity.py
temporal_identity.py
lifecycle.py
metrics.py
preview.py
visualization.py
llm.py
```

`service.py` boleh menjadi use-case layer atau compatibility facade, tetapi tidak boleh menjadi dumping ground seluruh logic domain.

Shared schema lintas domain berada di:

```text
app/features/shared/
```

`app/schemas/*` diperlakukan sebagai compatibility facade bila source of truth sudah berada di `app/features/*`.

Untuk kode internal baru, utamakan import langsung dari:

```text
app.features.<domain>.schemas
app.features.shared.*
```

`app/routers/*` yang hanya berisi:

```python
from app.features... import router
```

diperlakukan sebagai compatibility facade.

Untuk registration baru di `app/main.py`, utamakan import langsung dari:

```text
app.features.<domain>.router
```

`app/services/*` lama yang hanya me-reexport logic feature diperlakukan sebagai compatibility facade.

Jangan tambah business logic baru ke facade tersebut.

`app/repositories/*` tetap menjadi rumah SQL/raw persistence.

`app/features/<domain>/repository.py` berfungsi sebagai domain barrel menuju repository shared yang relevan, bukan tempat menaruh SQL baru.

Jika menambah module backend baru, hindari langsung membuat facade baru di `app/schemas/*` atau `app/routers/*` kecuali dibutuhkan untuk compatibility bertahap.

Sebelum menghapus facade lama, pastikan seluruh:

- import internal,
- test,
- patch path,

sudah pindah ke jalur `app.features.*` atau `app.features.shared.*`.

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

---

## Refactor Policy

Refactor hanya bila ada kebutuhan nyata.

**Kebutuhan nyata termasuk architectural pressure**, bukan hanya bug.

Refactor dianggap justified bila:

- duplikasi logic menyebabkan bug atau perubahan harus diulang di banyak tempat;
- satu module mencampur HTTP, business rule, persistence, client call, atau beberapa concern independen;
- kontrak lintas layer perlu dibuat eksplisit;
- fitur baru sulit ditambahkan tanpa pemisahan responsibility;
- module sudah menjadi architectural hotspot;
- file >800 lines dan perubahan baru akan menambah responsibility/coupling;
- function besar memiliki banyak side effect atau decision branch;
- business rule yang sama mulai muncul di beberapa workflow;
- dependency direction mulai menjadi circular/ambigu.

Jangan refactor bila hanya:

- rename stylistik;
- membuat folder lebih dalam tanpa boundary baru;
- memecah cohesive module menjadi banyak file kecil tanpa manfaat;
- area sudah punya boundary jelas dan tidak ada pressure nyata.

Untuk migrasi modular backend, urutan refactor yang diutamakan:

1. Audit responsibility dan caller.
2. Tambah/konfirmasi characterization tests untuk behavior berisiko.
3. Pindahkan source of truth ke `app/features/<domain>/`.
4. Extract low-risk pure/domain logic terlebih dahulu.
5. Pertahankan facade lama di `app/routers/*`, `app/schemas/*`, atau `app/services/*` bila masih ada referensi.
6. Bersihkan import internal ke `app.features.*` dan `app.features.shared.*`.
7. Hapus facade lama hanya setelah referensinya benar-benar nol dan validasi backend tetap hijau.

Jangan melakukan blind rewrite terhadap large working module.

Behavior preservation lebih penting daripada pengurangan line count.

---

## Known Architectural Hotspot: Issue Detection

File:

```text
apps/api/app/features/issue_detection/service.py
```

adalah known legacy architectural hotspot.

File ini secara historis menampung terlalu banyak responsibility, termasuk:

- metrics,
- embeddings,
- clustering,
- cluster refinement,
- LLM generation,
- matching,
- assignment,
- event identity,
- merge/reconciliation,
- lifecycle,
- preview,
- visualization.

Jangan menambah major responsibility baru ke file ini.

Arah arsitektur Issue Detection harus memisahkan concern berdasarkan domain, misalnya:

```text
pipeline.py
embedding.py
clustering.py
cluster_refinement.py
cluster_quality.py
generation.py
assignment.py
matching.py
event_identity.py
temporal_identity.py
merge.py
reconciliation.py
llm.py
metrics.py
preview.py
visualization.py
lifecycle.py
```

Nama file dapat menyesuaikan dependency graph aktual.

Jangan memecah file hanya demi line count.

Setiap extraction harus memiliki responsibility yang jelas.

`service.py` boleh tetap menjadi compatibility facade/use-case facade, tetapi jangan dikembalikan menjadi source of truth seluruh Issue Detection.

Jangan mengganti god module ini dengan god module baru seperti:

```text
utils.py
helpers.py
manager.py
service_v2.py
```

### Issue Detection Domain Rules

Untuk Issue Detection:

- event/case identity harus memiliki canonical implementation;
- temporal identity untuk `SPECIFIC_EVENT` tidak boleh tersebar di beberapa module;
- issue-to-issue merge semantics harus memiliki satu canonical implementation;
- reconciliation policy (`PREEXISTING`, `NEW_THIS_CYCLE`) harus terpisah dari generic merge semantics;
- clustering tidak boleh mengimplementasikan issue merge;
- generation tidak boleh menduplikasi merge rule;
- pipeline hanya mengorkestrasi step;
- LLM infrastructure tidak boleh menentukan identity semantics;
- preview/manual flow tidak boleh diam-diam mengubah behavior normal Job 5.

Preserve documented Job 5 invariants di:

```text
docs/issue-detection/
```

sebagai architectural source of truth.

Saat structural refactor, jangan diam-diam mengubah:

- threshold,
- HDBSCAN behavior,
- assignment rule,
- merge rule,
- event identity rule,
- prompt,
- LLM configuration,
- lifecycle timing,
- persistence semantics.

---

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

---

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

### Architectural Validation

Untuk meaningful code change, review juga:

```bash
git diff --stat
git diff
find . -name '*.py' -not -path './.venv/*' -not -path '*/migrations/*' -print0 \
  | xargs -0 wc -l \
  | sort -nr \
  | head -30
```

Jika changed handwritten source file >800 lines, explicitly review:

- apakah file tetap cohesive;
- apakah perubahan menambah responsibility baru;
- apakah extraction seharusnya dilakukan sebelum task dianggap selesai.

---

## Test Guidance

- Contract/smoke tests backend berada di `apps/api/tests/`.
- Tambah test saat mengubah route registration, pipeline validation, content scheduling, worker contract, atau behavior lintas API-worker.
- Test tidak boleh membutuhkan DB atau worker hidup kecuali memang integration test eksplisit.
- Saat refactor high-risk business logic, tambah characterization/regression test sebelum extraction bila coverage belum cukup.
- Test harus memvalidasi behavior/domain invariant, bukan internal file layout.
- Jangan melemahkan assertion hanya agar refactor lulus.

---

## File Besar Yang Masih Diterima

File besar boleh tetap besar jika responsibility-nya tetap cohesive dan tidak menjadi dumping ground.

Contoh existing file yang **tidak perlu dipecah hanya karena line count**:

- `apps/api/app/repositories/content_repository.py`
- `apps/api/app/services/pipeline_orchestrator.py`
- `apps/web/src/App.tsx`
- `apps/web/src/components/PlatformLab.tsx`
- `packages/python/instagram_scraper_core/.../browser_session.py`

Namun status ini bukan exemption permanen.

Jika file tersebut mulai:

- menampung concern baru yang independen;
- memiliki banyak side effect lintas domain;
- menjadi source of truth untuk business rule yang tidak terkait;
- sulit diuji secara terpisah;

maka evaluasi extraction tetap wajib.

Jangan pecah file cohesive tanpa manfaat langsung dan validasi kuat.

---

## Cara Menambah Fitur

### Backend

Untuk domain baru atau domain yang sudah bermigrasi:

```text
app/features/<domain>/
```

adalah source of truth.

Gunakan:

- `router.py` untuk HTTP/domain endpoint layer;
- `schemas.py` untuk schema domain;
- repository shared di `app/repositories/` untuk raw SQL/persistence;
- `service.py` untuk use-case/facade bila masih sederhana;
- module responsibility-specific di dalam feature untuk domain kompleks.

Contoh:

```text
app/features/issue_detection/
├── router.py
├── schemas.py
├── service.py
├── pipeline.py
├── clustering.py
├── matching.py
├── merge.py
└── lifecycle.py
```

Jangan menambah business rule baru ke compatibility facade lama di:

```text
app/services/*
app/routers/*
app/schemas/*
```

kecuali memang diperlukan untuk backward compatibility.

### Frontend

- API function di `src/lib/api/<domain>.ts`.
- Shared type di `types.ts`.
- Workflow state di `src/hooks/`.
- Page wrapper di `src/pages/`.
- Component reusable di `src/components/<domain>/`.

### Worker

- Contract di `app/contracts.py`.
- Endpoint di router domain.
- Logic di `app/services/` atau shared scraper core.
- Core crawl/scroll behavior harus tetap satu source of truth.

---

## New Feature Placement Checklist

Sebelum menambah non-trivial feature, jawab secara internal:

1. Domain apa yang memiliki behavior ini?
2. Apakah module cohesive untuk domain tersebut sudah ada?
3. Apakah saya sedang menambah responsibility baru ke file yang tidak terkait langsung?
4. Apakah business rule ini sudah ada di tempat lain?
5. Apakah perubahan ini menciptakan dependency cycle?
6. Bisakah core decision diuji secara independen?
7. Apakah touched file sudah menjadi architectural hotspot?
8. Apakah compatibility facade sedang saya jadikan source of truth lagi?

Jika #3, #4, #5, atau #8 = ya, evaluasi ulang placement sebelum coding.

---

## Final Self-Review

Sebelum task dinyatakan selesai, cek:

- Apakah saya membuat god module baru?
- Apakah saya membuat existing hotspot makin luas?
- Apakah saya menduplikasi business rule?
- Apakah saya membuat generic dumping-ground helper?
- Apakah established behavior tetap sama?
- Apakah dependency direction masih jelas?
- Apakah relevant tests sudah dijalankan?
- Apakah file yang berubah menjadi terlalu besar/kompleks?
- Apakah developer berikutnya akan tahu di mana responsibility ini seharusnya berada?

Jika ada architectural regression, perbaiki sebelum menyelesaikan task.

---

## Catatan Environment

Environment terakhir mencatat `npm run build` gagal karena Node/WSL:

```text
WSL 1 is not supported. Please upgrade to WSL 2 or above.
Could not determine Node.js install directory
```

Gunakan WSL2/native sebelum refactor frontend besar.

---

## Priority Order

Jika ada tradeoff, gunakan urutan:

```text
1. Correctness
2. Preserve business invariants
3. Testability
4. Clear domain boundaries
5. Maintainability
6. Backward compatibility
7. Readability
8. File size
```

Mengurangi line count hanya bernilai jika memperbaiki arsitektur.
