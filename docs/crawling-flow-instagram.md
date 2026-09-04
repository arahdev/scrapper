# Crawling Flow

Dokumen ini menjelaskan flow crawling Instagram yang aktif saat ini, terutama pipeline `post -> caption -> comment`.

## Boundary Sistem

- `apps/web` hanya memanggil `apps/api`
- `apps/api` mengurus validasi request, orchestration pipeline, persistence, dan query hasil
- `services/instagram-worker` hanya mengeksekusi crawling
- `packages/python/instagram_scraper_core` menyimpan logic scanning HTML, extraction mode, preview, dan scrolling

## Extraction Mode

- `post`: discover daftar post dari profile target
- `caption`: ambil detail post seperti caption, like count, comment count, published time
- `comment`: ambil daftar comment dari halaman post

## Konsep Pipeline Saat Ini

Pipeline dibagi menjadi 3 job logical:

1. `Job 1 - DISCOVER_PROFILE_POSTS`
2. `Job 2 - EXTRACT_POST_DETAIL`
3. `Job 3 - EXTRACT_POST_COMMENTS`

Aturan utamanya:

- `Job 1` boleh menemukan banyak post kapan saja
- hasil `Job 1` tidak langsung diproses oleh `Job 2` dan `Job 3`
- content baru harus menunggu masa matang sesuai `content_mature_hours`, default `2 jam`
- `Job 2` dan `Job 3` memilih item dari `social_contents` berdasarkan `next_*_crawl_at`

Konfigurasi backend:

- `CONTENT_MATURE_HOURS=2` menjadi default/fallback jika setting database belum ada
- nilai aktif disimpan sebagai `content_mature_hours` di tabel `app_settings`
- admin dapat mengubah nilai dari halaman `Admin Settings` tanpa restart service

## Run Discover Once

`Run Discover Once` hanya menjalankan `Job 1`.

Flow:

1. API memvalidasi account dan extraction config mode `post`
2. API memanggil `instagram-worker`
3. worker membuka target profile dan mengekstrak daftar post
4. hasil disimpan ke `social_contents`

Untuk content baru:

- insert row baru ke `social_contents`
- `detail_status = 'WAITING'`
- `comment_status = 'SKIPPED'`
- `comment_status_reason = 'comment_count_unavailable'`
- `first_discovered_at = now()`
- `last_seen_at = now()`
- `next_detail_crawl_at = published_at + content_mature_hours` jika `published_at` tersedia dan belum mature
- `next_comment_crawl_at = null`

Untuk content existing:

- update `last_seen_at`
- update metadata ringan seperti `content_type`, `media_type`, `author_username`, `media_url`
- `next_detail_crawl_at` tidak di-reset
- `next_comment_crawl_at` tidak di-reset

Jadi post yang baru ditemukan tidak langsung masuk proses detail/comments.

## Auto Pipeline Scheduler

Auto pipeline dijalankan oleh `celery beat` yang memanggil pengecekan due schedule secara periodik. Eksekusi crawling tetap berjalan lewat pipeline dan worker yang sama.

Mode jadwal:

- `SCHEDULE_MODE=interval`: mode default dan behavior existing. Auto pipeline berikutnya dijadwalkan `now + PIPELINE_AUTO_INTERVAL_HOURS`, default `6` jam.
- `SCHEDULE_MODE=fixed_time`: auto pipeline berjalan pada daftar jam harian di `SCHEDULE_FIXED_TIMES`, contoh `09:00,12:00,15:00,18:00`.

Semua jam fixed-time memakai timezone aplikasi dari `CELERY_TIMEZONE`. Setelah satu jadwal due diklaim, backend langsung menyimpan `next_scheduled_run_at` ke slot berikutnya yang strict lebih besar dari waktu claim, sehingga poll scheduler berikutnya tidak mengeksekusi slot jam yang sama lagi.

Nilai env menjadi default awal/fallback. Jadwal aktif per platform dapat diubah dari halaman `Running Jobs` melalui tombol schedule pada panel `Pipeline Status`; perubahan tersebut disimpan di tabel `pipeline_statuses`.

## Run Full Pipeline Once

`Run Full Pipeline Once` tetap memulai dari `Job 1`, tetapi `Job 2` dan `Job 3` tidak lagi memakai langsung daftar hasil `Job 1`.

Flow:

1. `Job 1` discover profile posts dan update `social_contents`
2. `Job 2` query `social_contents` yang memang sudah due untuk detail crawl
3. `Job 3` query `social_contents` yang memang sudah due untuk comments crawl

Jadi walaupun dipanggil dari satu tombol manual, backend tetap mengikuti konsep scheduler maturity.

## Filter Job 2

`Job 2` sekarang hanya fokus ke content yang detail-nya belum selesai.

Item masuk `Job 2` jika:

- `platform = 'instagram'`
- `detail_status IN ('WAITING', 'PENDING', 'PARTIAL', 'FAILED')`
- dan memenuhi salah satu:
  - `published_at IS NULL`
  - `maturity_status = 'IMMATURE'` dan `published_at + content_mature_hours <= NOW()`
  - `maturity_status = 'MATURE'`, `published_at + content_mature_hours <= NOW()`, `next_detail_crawl_at <= NOW()`, dan `is_engagement_final = false`

Query konsepnya:

```sql
SELECT *
FROM social_contents
WHERE platform = 'instagram'
  AND detail_status IN ('WAITING', 'PENDING', 'PARTIAL', 'FAILED')
  AND (
    published_at IS NULL
    OR (
      maturity_status = 'IMMATURE'
      AND published_at IS NOT NULL
      AND published_at + (:content_mature_hours * interval '1 hour') <= NOW()
    )
    OR (
      maturity_status = 'MATURE'
      AND published_at IS NOT NULL
      AND published_at + (:content_mature_hours * interval '1 hour') <= NOW()
      AND next_detail_crawl_at <= NOW()
      AND coalesce(is_engagement_final, false) = false
    )
  )
ORDER BY first_discovered_at ASC
LIMIT ...;
```

Catatan penting:

- setelah optimasi efisiensi terbaru, `detail_status = 'DONE'` tidak ikut `Job 2` lagi
- jadi caption/detail yang sudah selesai tidak akan di-recrawl oleh pipeline utama

Jika request manual memakai `specific_target`, backend juga menambahkan filter `target_account_id`.

## Filter Job 3

`Job 3` hanya boleh memproses content yang:

- `platform = 'instagram'`
- `detail_status IN ('DONE', 'PARTIAL')`
- `maturity_status = 'MATURE'`
- `comment_status IN ('WAITING', 'PENDING', 'PARTIAL', 'SKIPPED')`
- `comment_count > 0`
- `next_comment_crawl_at <= NOW()`

Query konsepnya:

```sql
SELECT *
FROM social_contents
WHERE platform = 'instagram'
  AND detail_status IN ('DONE', 'PARTIAL')
  AND maturity_status = 'MATURE'
  AND comment_status IN ('WAITING', 'PENDING', 'PARTIAL', 'SKIPPED')
  AND comment_count > 0
  AND next_comment_crawl_at <= NOW()
ORDER BY next_comment_crawl_at ASC
LIMIT ...;
```

Jika request manual memakai `specific_target`, backend juga menambahkan filter `target_account_id`.

`SKIPPED` tetap masuk filter Job 3 supaya row bisa dievaluasi ulang. Contohnya, content yang sebelumnya `SKIPPED` karena `comments_enabled = false` atau `comment_count < comments_min_count` bisa dicrawl pada run berikutnya jika target comment crawl dinyalakan atau jumlah komentar sudah memenuhi threshold.

## Scheduling Setelah Job 2

Setelah `Job 2` sukses:

- update `caption`, `published_at`, `like_count`, `comment_count`, `share_count`, `hashtags`
- set `last_detail_crawled_at = now()`
- hitung `next_detail_crawl_at` baru berdasarkan umur content
- update `is_engagement_final`

Aturan scheduling detail:

- umur `0-24 jam` -> `now() + 6 jam`
- umur `1-3 hari` -> `now() + 12 jam`
- umur `3-7 hari` -> `now() + 24 jam`
- umur `>7 hari` -> `now() + 7 hari`

Aturan `is_engagement_final` untuk detail:

- jika `detail_status = 'DONE'` dan `comment_status = 'DONE'` -> `true`
- selain itu, umur `<= 7 hari` -> `false`
- umur `> 7 hari` -> `true`

Jika `comment_count = 0`, backend langsung set:

- `comment_status = 'DONE'`

Jika `published_at` belum tersedia, backend memakai:

- `first_discovered_at`

sebagai dasar umur content.

Jika `published_at` masih kosong saat scheduling detail:

- backend memberi retry cepat `30 menit`
- `is_engagement_final` tetap `false`

## Scheduling Setelah Job 3

Setelah `Job 3` sukses:

- upsert data ke `social_comments`
- skip row hasil worker dengan `comment_text` kosong, `null`, atau hanya whitespace
- hitung total komentar unik yang tersimpan sebagai `comments_collected_count`
- set `last_comment_crawled_at = now()`
- hitung `next_comment_crawl_at` baru berdasarkan umur content
- update `is_engagement_final` bila umur content sudah melewati window final

Aturan scheduling comments:

- umur `0-24 jam` -> `now() + 6 jam`
- umur `1-3 hari` -> `now() + 12 jam`
- umur `3-7 hari` -> `now() + 24 jam`
- umur `>7 hari` -> `now() + 7 hari`

Aturan `is_engagement_final` untuk comments:

- jika `detail_status = 'DONE'` dan `comment_status = 'DONE'` -> `true`
- selain itu, umur `<= 7 hari` -> `false`
- umur `> 7 hari` -> `true`

Status comment:

- `DONE` jika `comments_collected_count >= comment_count`
- `PARTIAL` jika komentar yang terkumpul masih di bawah target

Policy tambahan untuk comments retry:

- toleransi target diprioritaskan lebih dulu
- jika worker berhenti dengan `reached_end`, content dianggap selesai dan status diubah ke `DONE`
- label `target_tolerance_reached_end` hanya dipakai jika `target_comments >= 250` dan hasil terkumpul sudah minimal `70%` dari target
- jika hasil masih `PARTIAL`, backend akan cek apakah ada progress dibanding crawl sebelumnya
- jika `comments_collected_count` tidak bertambah sama sekali selama `2` kali crawl berturut-turut, status diubah ke `DONE` agar tidak terus memboroskan resource

Field tambahan untuk observability comments:

- `comment_status_reason`
  - contoh: `target_reached`, `target_tolerance_reached_end`, `max_scroll_reached`, `stop_after_no_new_items`, `reached_end`, `no_progress_limit_reached`, `no_comments`
- `comment_no_progress_runs`
  - menghitung berapa kali crawl comments berturut-turut tidak menambah jumlah comment unik yang tersimpan

## Scrolling Comment

`Job 3` sekarang sudah memakai scrolling di worker.

Flow comment crawling:

1. `Job 2` lebih dulu mengisi `comment_count` ke `social_contents`
2. `Job 3` mengambil content yang due dan `comment_count > 0`
3. backend mengirim `execution_options` ke worker:
   - `target_comment_count`
   - `max_scroll`
   - `stop_after_no_new_items`
4. worker melakukan loop `scroll_once()` sampai:
   - target `comment_count` tercapai, atau
   - `max_scroll` habis, atau
   - beberapa scroll berturut-turut tidak menambah row baru, atau
   - area comment sudah `reached_end`

### Catatan Development: Running Job vs Lab

Temuan penting dari troubleshooting comment crawl Instagram:

- `Instagram Lab` dan `Running Jobs` memang memakai core worker yang sama untuk comment scroll.
- Kasus `Lab aman` tetapi `Running Job` berhenti lebih cepat dengan `reached_end` terbukti bukan karena selector/config berbeda, melainkan karena timing panel comment pada konteks headless dan fresh-open.
- Akar masalahnya adalah heuristik stop (`reached_end` dan `stop_after_no_new_items`) bisa aktif terlalu cepat sebelum panel comment benar-benar stabil.
- Perbaikan yang efektif adalah menambahkan fase warm-up/stabilization di core comment loop worker. Beberapa putaran awal scroll tetap dijalankan, tetapi belum boleh menghentikan loop karena `reached_end` atau stagnation.
- Insight ini penting dijaga: jika muncul regresi serupa di masa depan, prioritaskan audit timing/stabilization dan heuristik stop di core worker, bukan langsung memecah flow Lab dan Running Jobs menjadi dua algoritma berbeda.
- `comment_count` dari Instagram juga perlu dipahami sebagai total parent comment + reply. Untuk crawl yang saat ini fokus ke parent comments, angka tersebut lebih aman diperlakukan sebagai target referensi/upper bound, bukan bukti bahwa semua item harus selalu bisa terkumpul sebagai row komentar unik.

## Advanced Limits Saat Ini

Yang sudah aktif dipakai backend:

- `initial_limits.max_posts`
- `incremental_limits.max_new_posts`
- `initial_limits.max_scroll`
- `incremental_limits.max_scroll`
- `initial_limits.stop_after_no_new_items`
- `incremental_limits.stop_after_no_new_items`

Pemakaiannya:

- `max_posts` / `max_new_posts` membatasi jumlah content due yang diambil untuk stage berikutnya
- `max_scroll` dan `stop_after_no_new_items` dipakai `Job 3` untuk scrolling comments

Yang masih belum dipakai penuh:

- `stop_after_existing_items`

## Tabel Database

### `social_contents`

Field penting:

- `next_detail_crawl_at`
  - jadwal kapan item boleh dipertimbangkan lagi oleh `Job 2`
  - basis utamanya umur content dari `published_at`
  - fallback ke `first_discovered_at` atau retry cepat jika `published_at` belum ada
- `next_comment_crawl_at`
  - jadwal kapan item boleh dipertimbangkan lagi oleh `Job 3`
  - dipakai untuk menahan retry comment agar tidak berjalan pada setiap run
- `is_engagement_final`
  - penanda bahwa content dianggap final untuk pipeline utama
  - prioritas utamanya sekarang berbasis completion: `detail_status = 'DONE'` dan `comment_status = 'DONE'`
  - fallback lama berbasis umur `> 7 hari` tetap ada sebagai safety net scheduler
  - jika sudah `true`, update dari flow comment tidak akan menurunkannya lagi ke `false`
  - pada flow efisiensi saat ini, field ini masih relevan untuk scheduling, tetapi `detail_status = 'DONE'` tetap menjadi penghalang utama agar item tidak masuk `Job 2` lagi

- `platform`
- `target_account_id`
- `content_url`
- `content_type`
- `caption`
- `like_count`
- `comment_count`
- `share_count`
- `published_at`
- `detail_status`
- `comment_status`
- `first_discovered_at`
- `last_seen_at`
- `next_detail_crawl_at`
- `next_comment_crawl_at`
- `last_detail_crawled_at`
- `last_comment_crawled_at`
- `comments_collected_count`
- `is_engagement_final`
- `comment_status_reason`
- `comment_no_progress_runs`

### `social_comments`

Field penting:

- `content_id`
- `comment_external_id`
- `parent_comment_id`
- `username`
- `comment_text`
- `like_count`
- `reply_count`
- `commented_at`
- `comment_url`

### `social_extraction_jobs`

Audit trail job runtime API -> worker.

### `social_pipeline_executions`

Ringkasan eksekusi pipeline untuk UI operational workspace.

## Ringkasan

Flow crawling saat ini:

1. `Job 1` menemukan post dan simpan ke `social_contents`
2. post baru menunggu matang sesuai `content_mature_hours`, default `2 jam`
3. `Job 2` hanya mengambil content yang sudah due untuk detail
4. `Job 3` hanya mengambil content yang sudah due untuk comments
5. `Job 3` memakai scrolling worker dan target `comment_count`

Auto pipeline yang memulai cycle crawling dapat memakai interval 6 jam atau daftar fixed-time harian. Ini hanya mengatur kapan cycle dimulai; pemilihan content Job 2 dan Job 3 tetap mengikuti kolom `next_detail_crawl_at` dan `next_comment_crawl_at`.

Kesimpulan penting:

- post baru dari `Job 1` tidak langsung diproses
- pemilihan item `Job 2` dan `Job 3` sekarang berbasis jadwal crawl di database
- backend sudah bergerak ke model scheduler-driven, bukan chain langsung dari hasil discovery
