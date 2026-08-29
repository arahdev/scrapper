# Issue Metrics Refresh

Dokumen ini menjelaskan `issue_metrics_refresh`, yaitu proses yang menghitung growth, momentum, dan priority score issue secara precomputed.

## Ringkasan

`issue_metrics_refresh` adalah step terpisah dari Global Issue Detection.

Tujuannya:

- menghitung metrik ranking issue setelah assignment issue selesai
- menyimpan hasilnya ke `social_issue_metrics`
- membuat halaman public/admin membaca skor siap pakai
- menghindari agregasi berat saat user membuka halaman issue

Source of truth ranking issue adalah tabel `social_issue_metrics`, bukan perhitungan realtime di page.

## Kapan Berjalan

### Otomatis dari pipeline

Saat full pipeline berjalan:

```text
Job 4 Content Enrichment
        -> sukses
Job 5 Global Issue Detection
        -> sukses
Job 7 Issue Metrics Refresh
```

Setelah Job 5 sukses, backend membuat row `pipeline_runs` baru:

```text
job_type = issue_metrics_refresh
target_account_id = null
target_account = Issue Metrics Refresh
cycle_id = cycle yang sama dengan Job 5
```

Job 7 tidak menunggu Job 6 Comment Enrichment. Job 6 juga tidak menunggu Job 7.

```text
Job 5 sukses
   |-> Job 6 Comment Enrichment
   `-> Job 7 Issue Metrics Refresh
```

Jika Job 7 gagal, Job 5 tetap sukses. Error Job 7 dicatat di row Job 7 sendiri.

### Manual dari halaman admin

Manual refresh ada di:

```text
apps/web
Issue Detection page
Tab Pipeline
Card Issue Metrics
Button Refresh Issue Metrics
```

Tombol itu memanggil:

```text
POST /issue-detection/issue_metrics_refresh/run
```

Alur backend manual:

```text
IssueDetectionPage.tsx
        -> handleRun("issue_metrics_refresh")
apps/web/src/lib/api/issue-detection.ts
        -> POST /issue-detection/issue_metrics_refresh/run
apps/api/app/features/issue_detection/router.py
        -> enqueue_issue_detection("issue_metrics_refresh", payload)
apps/api/app/tasks/issue_detection.py
        -> run_issue_detection_step_task
        -> _run_tracked_step("issue_metrics_refresh")
apps/api/app/features/issue_detection/service.py
        -> refresh_issue_metrics()
```

Manual `Refresh Issue Metrics` hanya menghitung ulang metric. Tombol ini tidak menjalankan embedding, assignment, clustering, atau generate issue.

### Manual setelah full issue detection

Jika user menjalankan manual full issue detection:

```text
Run Full Issue Detection
```

dan step `run_issue_detection_pipeline` sukses, backend juga mencoba enqueue `issue_metrics_refresh`.

Artinya manual full issue detection ikut memicu refresh metric setelah issue selesai dibuat/diassign.

## Data Yang Dihitung

Metric dihitung per `(issue_id, platform)` dari content yang:

- punya assignment `ASSIGNED`
- punya `issue_id`
- sesuai `assignment_version` aktif
- berasal dari platform yang sedang diproses

Timestamp content:

```text
published_at
fallback created_at
```

`assigned_at` tidak dipakai sebagai timestamp growth.

## Window Growth

Default window:

```env
ISSUE_GROWTH_WINDOW_HOURS=6
```

Current window:

```text
now() - ISSUE_GROWTH_WINDOW_HOURS sampai now()
```

Previous window:

```text
now() - 2 * ISSUE_GROWTH_WINDOW_HOURS sampai now() - ISSUE_GROWTH_WINDOW_HOURS
```

Field utama:

- `current_window_count`
- `previous_window_count`
- `absolute_growth`
- `growth_rate`
- `growth_level`
- `growth_score`
- `volume_score`
- `engagement_score`
- `recency_score`
- `priority_score`
- `calculated_at`

## Redis Lock

Refresh memakai Redis lock per platform agar tidak ada dua refresh metric berjalan bersamaan.

Jika lock sudah ada:

```text
issue_metrics_refresh diskip
Job utama tidak gagal
```

Ini penting karena Job 7 bisa dipicu dari pipeline otomatis dan dari tombol manual.

## Dampak Ke Halaman Issue

Halaman public/admin issue list membaca metric dari `social_issue_metrics`.

Sort mode yang memakai metric precomputed:

- `recommended`
- `fastest_growth`
- `most_discussed`
- `most_engaged`
- `newest`

Response issue juga membawa:

```text
metrics_calculated_at
```

Field ini dipakai untuk mengetahui kapan ranking issue terakhir dihitung.

## Catatan Operasional

- Jalankan migration sebelum memakai Job 7.
- Pastikan Redis aktif agar lock berjalan.
- Setelah perubahan threshold/env metric, jalankan manual `Refresh Issue Metrics` agar ranking langsung mengikuti konfigurasi baru.
- Jika issue baru muncul tetapi metric masih kosong, tunggu Job 7 berikutnya atau jalankan manual refresh.
