# Content Enrichment

Dokumen ini menjelaskan feature `content_enrichment`, termasuk mode manual dari halaman `Content Enrichment` dan mode otomatis sebagai `Job 4` global setelah crawling cycle selesai.

## Tujuan

Feature ini memperkaya `social_contents.caption_clean` dengan metadata analitik dari LLM:

- `should_enrich`
- `skip_reason`
- `primary_topic`
- `subtopic`
- `main_entity`
- `main_event`
- `location`
- `event_date`

Hasil enrichment dipakai oleh `issue_detection`. Jika content valid untuk analitik, backend juga menyiapkan row pending di:

- `social_content_embeddings`
- `social_content_issue_assignments`

## Core Processing

Core enrichment ada di `apps/api/app/features/content_enrichment/service.py`.

Entry point utama:

- `run_content_enrichment(...)`
- `run_content_enrichment_full_batches(...)`

Keduanya memakai logic yang sama untuk:

- load prompt
- batching dinamis
- request LLM
- parsing JSON
- request LLM tanpa retry otomatis untuk output bermasalah
- simpan hasil enrichment
- mark failed per content jika batch gagal

Jangan membuat implementasi LLM/prompt/parsing/batching baru di pipeline. Pipeline hanya boleh mengorkestrasi core ini.

Model LLM untuk enrichment dikontrol oleh `CONTENT_ENRICHMENT_LLM_MODEL`.
Default saat ini adalah `MiniMax-M2.7-highspeed`, sehingga enrichment tidak harus memakai `LLM_MODEL` global yang juga dipakai feature LLM lain.

Untuk rollback MiniMax, gunakan `CONTENT_ENRICHMENT_REASONING_ENABLED=true` dan `CONTENT_ENRICHMENT_REASONING_DISABLE_MODE=none`, sehingga backend tidak mengirim parameter disable thinking khusus Qwen.

Parser enrichment selalu memakai final answer dari `message.content`. `reasoning_content` hanya diperlakukan sebagai metadata/debug. Jika `message.content` kosong tetapi response punya `reasoning_content`, batch dikembalikan ke `PENDING` dan tidak di-parse sebagai JSON.

## Mode Manual

Mode manual berjalan dari halaman `Content Enrichment` melalui:

- `POST /content-enrichment/run`
- Celery task `app.tasks.content_enrichment.run_content_enrichment`

Mode ini tetap memakai input user:

- `batch_count`
- `batch_size`

Contoh default UI saat ini adalah `5` batch x `15` content.

Patokan operasional manual run: `Content per Batch` AI enrichment maksimal `15`. Nilai lebih besar dari `15` bisa membuat response LLM melebihi `requested_output_tokens=5000` dan batch error.

Mode manual tidak bergantung pada `cycle_id`. Kandidat tetap diambil global dari `social_contents` platform aktif yang belum selesai enrichment.

## Job 4 Global

`Job 4` adalah content enrichment otomatis yang dibuat setelah seluruh crawling target account dalam satu cycle selesai.

Trigger Job 4 berlaku untuk:

- manual `Run Full Pipeline Once`
- scheduled `Auto Pipeline`

Trigger Job 4 tidak berlaku untuk:

- `Run Discover Once`

## Pipeline Cycle

Satu cycle merepresentasikan satu batch crawling target account. Misalnya scheduler menjalankan 18 target, maka backend membuat satu `cycle_id` dan semua row `full_pipeline` untuk 18 target memakai `cycle_id` yang sama.

Alur cycle:

1. Backend membuat `cycle_id`.
2. Backend membuat seluruh row `pipeline_runs` untuk target dengan status `queued`.
3. Setelah semua row target tersimpan, backend baru dispatch Celery task per target.
4. Setiap target menyelesaikan `full_pipeline` masing-masing.
5. Setelah setiap target selesai, backend memanggil `try_finalize_pipeline_cycle(cycle_id)`.
6. Jika semua target dalam cycle sudah terminal, backend membuat satu row global `content_enrichment`.

Status target yang dianggap selesai:

- `succeeded`
- `failed`
- `skipped`
- `cancelled`
- `timed_out`

Job 4 tetap berjalan walaupun sebagian target gagal.

## Patokan Cycle Selesai

Cycle dianggap selesai jika tidak ada row aktif untuk `full_pipeline` dalam cycle tersebut:

```sql
select count(*)
from pipeline_runs
where cycle_id = :cycle_id
  and job_type = 'full_pipeline'
  and status in ('queued', 'pending', 'running');
```

Hasil harus `0`, dan jumlah row `full_pipeline` dalam cycle harus lebih dari `0`.

## Row Job 4

Setelah cycle selesai, backend membuat satu row global di `pipeline_runs`:

```text
job_type = content_enrichment
target_account_id = null
target_account = Global Content Enrichment
cycle_id = cycle yang sama
status = queued
```

Job ini dibuat secara atomic. Database memiliki partial unique index agar satu cycle hanya punya satu row `content_enrichment`.

## Kandidat Job 4

Job 4 mengambil kandidat secara global dari seluruh content pending di database. Kandidat tidak difilter berdasarkan:

- `target_account_id`
- `cycle_id`

Artinya, jika manual full pipeline hanya memilih 1 target, Job 4 tetap memproses semua kandidat pending global yang memenuhi syarat.

Kandidat eligible:

- `social_contents.platform` sesuai platform
- `caption_clean` tersedia dan tidak kosong
- belum punya enrichment row, atau status enrichment `PENDING`, `FAILED`, atau `PROCESSING` stale

## Full Batch 30

Job 4 hanya memproses batch penuh ukuran `30`.

Rumus:

```python
candidate_count = count_pending_candidates()
processable_count = (candidate_count // 30) * 30
deferred_count = candidate_count - processable_count
total_batches = processable_count // 30
```

Contoh:

```text
29 kandidat  -> proses 0, tunda 29
65 kandidat  -> proses 60, tunda 5
217 kandidat -> proses 210, tunda 7
```

Sisa kurang dari 30 tetap pending. Sisa tersebut akan tergabung dengan kandidat dari cycle berikutnya.

Jika kandidat kurang dari 30, Job 4 tetap selesai dengan status `succeeded` dan `processed = 0`.

## Atomic Claim

Candidate claim memakai FIFO dan atomic locking:

- urutan `social_contents.id asc`
- `FOR UPDATE ... SKIP LOCKED`
- row langsung di-mark `PROCESSING`

Tujuannya agar manual enrichment dan Job 4 tidak memproses kandidat yang sama pada waktu bersamaan.

Dalam satu execution, content yang sudah dicoba tidak diambil lagi di batch berikutnya. Jika content gagal, statusnya tetap retryable untuk run berikutnya.

## Timeout dan Retry LLM

Request LLM memakai `LLM_READ_TIMEOUT_SECONDS` dengan default `180` detik.

Timeout batch dikontrol oleh `CONTENT_ENRICHMENT_TIMEOUT_MAX_ATTEMPTS`.
Default-nya `1`, artinya batch yang timeout tidak di-retry langsung dalam execution yang sama. Batch tersebut di-mark `FAILED`, lalu content-nya akan masuk lagi sebagai kandidat retryable pada manual run atau Job 4 cycle berikutnya.

Jika suatu saat ingin retry langsung, naikkan nilai `CONTENT_ENRICHMENT_TIMEOUT_MAX_ATTEMPTS`, misalnya `2` atau `3`. Retry timeout memakai exponential backoff.

`CONTENT_ENRICHMENT_TIMEOUT_MAX_ATTEMPTS` bukan counter permanen lintas cycle. Jika batch timeout dan berakhir `FAILED`, content tersebut tetap bisa masuk lagi pada cycle berikutnya.

Catatan retry enrichment:

| Env | Berlaku untuk | Scope |
| --- | --- | --- |
| `CONTENT_ENRICHMENT_TIMEOUT_MAX_ATTEMPTS` | Timeout request LLM | Attempt batch dalam satu execution |
| `CONTENT_ENRICHMENT_MAX_RETRIES` | Legacy config | Tidak dipakai untuk retry/split output enrichment saat ini |

Output LLM rusak, JSON parse error, `finish_reason=length`, dan content kosong/reasoning-only dikembalikan ke `PENDING` tanpa retry otomatis. Jika dibutuhkan limit permanen seperti "content gagal 2 kali total lalu jangan diproses lagi", perlu counter attempt tersendiri di database.

## Progress Job 4

Progress disimpan di `pipeline_runs.stage_progress_json.job_4`.

Minimal payload:

```json
{
  "candidates_found": 217,
  "processable_candidates": 210,
  "deferred_candidates": 7,
  "batch_size": 30,
  "total_batches": 7,
  "batches_completed": 7,
  "processed": 210,
  "enriched": 205,
  "skipped": 3,
  "failed": 2
}
```

Row Job 4 tampil di halaman `Running Jobs` sebagai proses global. Metrik crawling pada row `full_pipeline` target tidak diganti dengan metrik enrichment.

## Relasi Dengan Issue Detection

Saat enrichment berhasil dan `should_enrich = true`, repository menyiapkan content untuk issue detection:

- insert/update `social_content_embeddings` dengan `embedding_status = PENDING`
- insert/update `social_content_issue_assignments` dengan `assignment_status = PENDING`

Jika `PIPELINE_ISSUE_DETECTION_ENABLED=true`, Job 4 yang sukses akan otomatis membuat `Job 5` global dengan `job_type = issue_detection`. Job 5 menjalankan `run_issue_detection_pipeline` end to end, bukan berhenti di Cluster Preview.

Parameter Job 5 diambil dari env pipeline:

- `PIPELINE_ISSUE_DETECTION_BATCH_SIZE`
- `PIPELINE_ISSUE_DETECTION_FORCE_REPROCESS`
- `PIPELINE_ISSUE_DETECTION_BACKFILL_MODE`

Default-nya `force_reprocess=false` dan `backfill_mode=false`, sehingga run otomatis bersifat rutin. Jika `backfill_mode=true`, Job 5 memakai cakupan histori issue detection sesuai `ISSUE_DETECTION_BACKFILL_DAYS`.

Detail issue detection ada di `docs/issue-detection.md`.
