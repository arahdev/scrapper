# Database Dictionary

Dokumen ini merangkum tabel aktif aplikasi, fungsi tiap tabel, data utama yang disimpan, relasi penting, dan catatan operasional untuk database manager.

Source of truth teknis tetap berada di Alembic migration `apps/api/alembic/versions/`. Dokumen ini dipakai sebagai peta kerja agar tim database bisa memahami fungsi bisnis tabel tanpa harus membaca seluruh migration dan repository SQL.

## Ringkasan Domain

| Domain | Tabel utama | Fungsi ringkas |
| --- | --- | --- |
| Auth dan user aplikasi | `app_users`, `app_refresh_tokens`, `app_auth_login_throttles` | Login portal/dashboard, sesi refresh token, dan proteksi brute-force |
| Platform dan akun | `social_platforms`, `social_source_accounts`, `social_target_accounts` | Registry platform, akun login scraper, dan akun target yang dicrawl |
| Crawling dan pipeline | `content_crawl_configs`, `content_crawl_jobs`, `pipeline_statuses`, `pipeline_runs` | Konfigurasi extraction, audit job worker, status scheduler, dan histori pipeline |
| Konten sosial | `social_contents`, `social_comments`, `social_user` | Post/content, komentar, dan identitas user sosial dari komentar |
| Content enrichment | `content_enrichment_configs`, `social_content_enrichments` | Metadata analitik hasil LLM per content |
| Comment enrichment | `social_comment_enrichments`, `comment_enrichment_jobs` | Sentiment, emotion, embedding komentar, dan audit Job 6 |
| Issue detection | `social_content_embeddings`, `social_content_issue_assignments`, `social_issues`, `social_issue_metrics`, `social_issue_cluster_runs`, `social_issue_cluster_snapshots`, `social_issue_cluster_snapshot_members`, `social_issue_merge_history`, `issue_detection_jobs` | Embedding, assignment content ke issue, issue operasional, metrik ranking issue, cluster preview, audit merge, dan audit job issue detection |

## Alur Data Utama

1. `social_platforms` mendefinisikan platform aktif seperti Instagram, Twitter/X, dan Threads.
2. `social_source_accounts` menyimpan akun login scraper untuk platform tersebut.
3. `social_target_accounts` menyimpan akun/page yang menjadi target crawling.
4. Pipeline membuat baris di `pipeline_runs` dan job teknis di `content_crawl_jobs`.
5. Worker menyimpan atau memperbarui post ke `social_contents`.
6. Comment crawl menyimpan komentar ke `social_comments` dan, bila tersedia, identitas komentator ke `social_user`.
7. Content enrichment membaca `social_contents.caption_clean` lalu menyimpan hasil analitik di `social_content_enrichments`.
8. Issue detection membuat embedding di `social_content_embeddings`, assignment di `social_content_issue_assignments`, lalu membentuk issue di `social_issues`.
9. Comment enrichment membaca `social_comments.comment_text` lalu menyimpan sentiment, emotion, dan embedding komentar di `social_comment_enrichments`.
10. Issue metrics refresh menghitung growth, momentum, dan priority score issue ke `social_issue_metrics`.
11. Portal analytics membaca agregasi dari `social_contents`, `social_content_enrichments`, dan metric issue precomputed dari `social_issue_metrics`.

## Auth dan User Aplikasi

### `app_users`

Fungsi:

- Menyimpan user aplikasi untuk login API, operational console, dan portal analytics.
- Mendukung login password dan Google Login.

Data utama:

- `id`: primary key UUID user aplikasi.
- `email`: email unik.
- `password_hash`: hash password. Bisa `null` untuk user yang hanya memakai Google Login.
- `google_sub`: identifier unik dari Google Identity.
- `display_name`, `picture_url`: profil user.
- `role`: role aplikasi, default `admin`.
- `is_active`: penanda user masih boleh login.
- `last_login_at`, `created_at`, `updated_at`: metadata waktu.

Relasi:

- Direferensikan oleh `app_refresh_tokens.user_id`.

Catatan database manager:

- Jangan menyimpan password mentah. Yang tersimpan hanya `password_hash`.
- `email` harus unik.
- `google_sub` punya unique index parsial untuk nilai non-null.
- Nonaktifkan user dengan `is_active = false`, bukan menghapus row, kecuali memang ingin menghapus seluruh refresh token terkait.

### `app_refresh_tokens`

Fungsi:

- Menyimpan sesi refresh token agar user tetap login setelah access token kedaluwarsa.

Data utama:

- `id`: primary key UUID refresh token.
- `user_id`: FK ke `app_users`.
- `token_hash`: hash token refresh, unik.
- `expires_at`: batas valid token.
- `last_used_at`: waktu terakhir dipakai.
- `revoked_at`: waktu token dicabut.
- `replaced_by_token_id`: token pengganti saat rotasi.

Relasi:

- `user_id` mengarah ke `app_users(id)` dengan `on delete cascade`.

Catatan database manager:

- Token mentah tidak disimpan di database.
- Row lama yang sudah expired/revoked bisa menjadi kandidat cleanup periodik setelah policy retensi disepakati.

### `app_auth_login_throttles`

Fungsi:

- Menyimpan state login gagal untuk membatasi brute-force.

Data utama:

- `scope`: cakupan throttle, misalnya email atau IP.
- `identifier`: nilai scope, misalnya alamat email atau IP client.
- `failure_count`: jumlah gagal beruntun.
- `last_failed_at`: waktu gagal terakhir.
- `locked_until`: waktu sampai login diblokir.

Relasi:

- Tidak memiliki FK. Primary key gabungan: `(scope, identifier)`.

Catatan database manager:

- Untuk membuka lock manual, row tertentu bisa dihapus atau `locked_until` dikosongkan setelah validasi operasional.
- Index `locked_until` membantu pencarian throttle aktif.

## Platform dan Akun

### `social_platforms`

Fungsi:

- Registry platform sosial yang didukung aplikasi.
- Menjadi referensi untuk base URL dan worker URL.

Data utama:

- `name`: primary key platform, misalnya `instagram`, `twitter`, `threads`.
- `display_name`: nama tampil.
- `platform_code`: kode pendek unik, misalnya `IG`, `X`, `TH`.
- `base_url`: URL platform.
- `worker_url`: URL service worker untuk platform.
- `is_active`: platform aktif atau tidak.

Relasi:

- Dipakai secara logis oleh tabel yang punya kolom `platform`, seperti `social_contents`, `social_target_accounts`, `content_crawl_jobs`, dan `pipeline_runs`.

Catatan database manager:

- `platform_code` dipakai untuk membentuk external id content/comment agar unik lintas platform.
- Perubahan `worker_url` memengaruhi routing job ke worker.

### `social_source_accounts`

Fungsi:

- Menyimpan akun login yang dipakai worker untuk scraping.
- Sebelumnya bernama `instagram_accounts`, lalu digeneralisasi menjadi social source account.

Data utama:

- `id`: UUID akun source.
- `platform`: platform akun.
- `account_key`: key unik internal.
- `label`: nama tampil.
- `username`: username akun login.
- `storage_state_path`: path file session browser.
- `session_status`: status session seperti valid, expired, atau belum ada.
- `last_checked_at`, `created_at`, `updated_at`: metadata waktu.

Relasi:

- Dipakai oleh service akun/session dan worker selection. Tidak semua relasi dibuat sebagai FK eksplisit.

Catatan database manager:

- `storage_state_path` perlu diperlakukan sensitif karena mengarah ke state login browser.
- Jangan hapus source account yang masih dipakai worker aktif tanpa koordinasi.

### `social_target_accounts`

Fungsi:

- Menyimpan akun/page/profil yang menjadi target crawling.

Data utama:

- `id`: primary key bigint.
- `platform`: platform target.
- `label`: nama tampil target.
- `username`: username target.
- `target_url`: URL profil target.
- `account_type`: kategori target, misalnya `MEDIA`, `GOVERNMENT`, `POLITICIAN`, `PUBLIC_FIGURE`, dan lain-lain.
- `is_active`: target masih masuk jadwal crawling atau tidak.
- `comments_enabled`: apakah comment crawl diaktifkan untuk target ini.
- `comments_crawl_mode`: mode comment crawl, `ALL` atau `MIN_COMMENT_COUNT`.
- `comments_min_count`: ambang minimal komentar untuk mode `MIN_COMMENT_COUNT`.
- `last_crawled_at`: waktu target terakhir dicrawl.
- `profile_picture_url`, `post_count`, `follower_count`, `following_count`, `profile_description`: metadata profil target.

Relasi:

- Direferensikan oleh `social_contents.target_account_id`.
- Direferensikan oleh `content_crawl_jobs.target_account_id`.
- `pipeline_runs.target_account_id` menyimpan id target untuk filter operasional, tetapi tidak dibuat FK eksplisit di migration saat ini.

Catatan database manager:

- Unique constraint ada pada `(platform, username)` dan `(platform, target_url)`.
- Untuk menghentikan crawling target, gunakan `is_active = false`, bukan menghapus row.
- Perubahan `comments_crawl_mode` dan `comments_min_count` memengaruhi volume data `social_comments`.

## Crawling dan Pipeline

### `content_crawl_configs`

Fungsi:

- Menyimpan konfigurasi extraction/crawling yang dipakai API dan worker.
- Tabel ini sebelumnya bernama `social_extraction_configs`, lalu direname menjadi `content_crawl_configs`.

Data utama:

- `id`: UUID konfigurasi.
- `platform`: platform konfigurasi.
- `name`: nama konfigurasi.
- `extraction_mode`: mode extraction, misalnya `post`, `caption`, atau `comment`.
- `candidate_selector`: selector kandidat di browser.
- `columns_json`: definisi kolom/field extraction dalam JSON string.
- `next_button_selector`: selector tombol next bila flow butuh pagination.

Relasi:

- Direferensikan oleh `content_crawl_jobs.config_id`.

Catatan database manager:

- Unique index menjaga kombinasi `(platform, extraction_mode, name)`.
- Perubahan `columns_json` bisa mengubah bentuk payload hasil worker, jadi perlakukan sebagai konfigurasi produksi.

### `content_crawl_jobs`

Fungsi:

- Audit dan state runtime job crawling yang dikirim API ke worker.
- Tabel ini sebelumnya bernama `social_extraction_jobs`.

Data utama:

- `id`: primary key bigserial internal.
- `job_id`: UUID job yang terlihat oleh API/UI.
- `platform`: platform job.
- `job_type` atau `extraction_mode`: jenis pekerjaan, misalnya crawl post/detail/comment.
- `target_account_id`: target yang diproses.
- `target_url`: URL target job.
- `config_id`: konfigurasi extraction.
- `pipeline_job_id`: link ke `pipeline_runs.job_id` bila job bagian dari pipeline.
- `assigned_worker`: worker yang menangani job.
- `status`: status job, misalnya queued/running/succeeded/failed.
- `started_at`, `finished_at`, `retry_count`, `error_message`.
- `result_json`: ringkasan hasil worker.

Relasi:

- `target_account_id` mengarah ke `social_target_accounts(id)`.
- `config_id` mengarah ke `content_crawl_configs(id)`.
- `pipeline_job_id` berhubungan logis dengan `pipeline_runs(job_id)`.

Catatan database manager:

- Row di tabel ini adalah audit operasional. Jangan dipakai sebagai source of truth content; source of truth content ada di `social_contents` dan `social_comments`.
- Job stale biasanya berstatus `queued` atau `running` terlalu lama dan bisa ditandai failed oleh aplikasi.

### `pipeline_statuses`

Fungsi:

- Menyimpan status scheduler pipeline per platform.
- Tabel ini sebelumnya bernama `social_pipeline_statuses`.

Data utama:

- `platform`: primary key.
- `mode`: status scheduler, misalnya stopped/manual/auto_running/error.
- `started_at`, `last_scheduled_run_at`, `next_scheduled_run_at`.
- `interval_label`: label jadwal scheduler. Untuk mode interval berisi cadence seperti `every 6 hours`; untuk fixed-time berisi daftar jam seperti `at 09:00, 12:00 Asia/Jakarta`.
- `schedule_mode`: mode jadwal auto pipeline, `interval` atau `fixed_time`.
- `schedule_interval_hours`: interval auto pipeline saat `schedule_mode = interval`.
- `schedule_fixed_times`: daftar jam harian untuk mode `fixed_time`, format `HH:MM`.
- `message`: pesan status untuk UI.
- `auto_payload_json`: payload yang dipakai scheduled run berikutnya.

Relasi:

- Tidak punya FK langsung.

Catatan database manager:

- Jika auto pipeline tidak jalan, cek `mode`, `next_scheduled_run_at`, dan `auto_payload_json`.
- Jadwal auto pipeline dapat diubah dari UI `Running Jobs`. Jika belum pernah diubah, env aplikasi menjadi default/fallback: `SCHEDULE_MODE=interval` memakai `PIPELINE_AUTO_INTERVAL_HOURS`, sedangkan `SCHEDULE_MODE=fixed_time` memakai `SCHEDULE_FIXED_TIMES` dengan timezone `CELERY_TIMEZONE`.
- Perubahan manual pada `auto_payload_json` bisa mengubah target dan behavior run otomatis berikutnya.

### `app_settings`

Fungsi:

- Menyimpan konfigurasi runtime global yang dapat diubah dari UI tanpa restart service.

Kolom penting:

- `key`: nama setting, misalnya `content_mature_hours`.
- `value`: nilai setting dalam format text.
- `created_at`, `updated_at`: waktu pembuatan dan perubahan setting.

Catatan database manager:

- `content_mature_hours` menentukan masa tunggu content baru sebelum eligible diproses Job 2/Job 3.
- Nilai valid `1` sampai `24` jam; default/fallback env adalah `CONTENT_MATURE_HOURS=2`.
- UI pengaturan ada di halaman `Admin Settings`.

### `pipeline_runs`

Fungsi:

- Histori eksekusi pipeline per tahap dan per target.
- Tabel ini sebelumnya bernama `social_pipeline_executions`.

Data utama:

- `job_id`: UUID primary key run.
- `cycle_id`: UUID siklus pipeline yang menghubungkan Job 1, Job 2, Job 3, Job 4, Job 5, dan Job 6.
- `platform`: platform run.
- `execution_type`: manual/auto atau tipe eksekusi lain.
- `job_type`: jenis tahap, misalnya discovery/detail/comment/content_enrichment/issue_detection/comment_enrichment.
- `target_account_id`, `target_account`: target run.
- `status`: queued/pending/running/succeeded/failed.
- `assigned_worker`: worker yang menangani.
- `stage_progress_json`: progress per tahap.
- `found`, `new_count`, `processed`, `failed`: metrik ringkas.
- `retry_kind`, `retry_payload_json`: data untuk retry dari UI.

Relasi:

- Berhubungan logis dengan `content_crawl_jobs.pipeline_job_id`.
- `cycle_id` dipakai untuk memastikan satu cycle hanya punya satu `content_enrichment`, satu `issue_detection`, dan satu `comment_enrichment`.

Catatan database manager:

- Index parsial menjaga satu row `content_enrichment`, satu row `issue_detection`, dan satu row `comment_enrichment` per `cycle_id`.
- Tabel ini penting untuk troubleshooting pipeline karena menyimpan `error_message`, progress, dan metrik.

## Konten Sosial

### `social_contents`

Fungsi:

- Fact table utama untuk post/content sosial yang ditemukan crawler.
- Menjadi sumber utama untuk portal analytics, enrichment, dan issue detection.

Data utama:

- Identitas content: `id`, `platform`, `target_account_id`, `external_id`, `shortcode`, `content_url`.
- Metadata author/media: `content_type`, `media_type`, `author_username`, `media_url`, `hashtags`.
- Teks: `caption` sebagai teks mentah dan `caption_clean` sebagai teks bersih untuk analitik.
- Engagement: `like_count`, `comment_count`, `share_count`, `view_count`, `repost_count`.
- Waktu content: `published_at`, `first_discovered_at`, `last_seen_at`, `created_at`, `updated_at`.
- Status crawl: `detail_status`, `comment_status`, `comment_status_reason`.
- Scheduler crawl: `next_detail_crawl_at`, `next_comment_crawl_at`, `last_detail_crawled_at`, `last_comment_crawled_at`.
- Comment progress: `comments_collected_count`, `comment_no_progress_runs`, `is_engagement_final`.
- Maturity: `maturity_status`, `mature_at`.

Catatan `comment_status`: `SKIPPED` dipakai untuk content yang belum eligible comment crawl, misalnya `comments_enabled = false`, `comment_count` belum tersedia, atau `comment_count` masih di bawah `comments_min_count`. Status ini bukan final permanen; Job 3 masih bisa mengevaluasi ulang row tersebut jika rule target berubah atau jumlah komentar sudah memenuhi syarat.

Relasi:

- `target_account_id` mengarah ke `social_target_accounts(id)`.
- Direferensikan oleh `social_comments.content_id`.
- Direferensikan oleh `social_content_enrichments.social_content_id`.
- Direferensikan oleh `social_content_embeddings.social_content_id`.
- Direferensikan oleh `social_content_issue_assignments.social_content_id`.
- Direferensikan oleh `social_issue_cluster_snapshot_members.social_content_id`.

Catatan database manager:

- Ini salah satu tabel terbesar dan paling penting.
- Unique constraint saat ini berfokus pada `(platform, external_id)`. External id dibentuk dengan `platform_code` agar aman lintas platform.
- Menghapus row content akan cascade ke komentar, enrichment, embedding, assignment, dan cluster snapshot member. Hindari hard delete kecuali retensi sudah jelas.
- `caption_clean` adalah input utama enrichment dan issue detection; perubahan manual dapat mengubah hasil analitik berikutnya.

### `social_comments`

Fungsi:

- Menyimpan komentar dari content sosial.

Data utama:

- `id`: primary key.
- `platform`: platform komentar.
- `content_id`: FK ke `social_contents`.
- `comment_external_id`: id komentar dari platform, sudah diprefix kode platform pada migration terbaru.
- `parent_comment_id`: id parent untuk reply/thread.
- `username`: username komentator.
- `social_user_id`: link ke `social_user` bila user berhasil dinormalisasi.
- `comment_text`: isi komentar.
- `like_count`, `reply_count`: engagement komentar.
- `commented_at`, `comment_url`.
- `username_picture_url`: avatar user bila tersedia.

Relasi:

- `content_id` mengarah ke `social_contents(id)` dengan `on delete cascade`.
- `social_user_id` mengarah ke `social_user(id)` dengan `on delete set null`.
- Direferensikan oleh `social_comment_enrichments.comment_id`.

Catatan database manager:

- Unique constraint ada pada `(content_id, comment_external_id)`.
- Tabel ini bisa tumbuh sangat cepat, terutama jika `comments_crawl_mode = ALL`.
- Jika komentar tampak duplikat, cek normalisasi `comment_external_id` dan `content_id`.
- Job 3 tidak menyimpan komentar jika `comment_text` kosong, `null`, atau hanya whitespace.

### `social_user`

Fungsi:

- Menyimpan identitas user sosial yang muncul dari komentar agar metadata komentator tidak hanya tersebar di `social_comments`.

Data utama:

- `id`: primary key.
- `platform`: platform user.
- `username`: username unik per platform.
- `username_picture_url`: avatar user bila tersedia.
- `created_at`, `updated_at`.

Relasi:

- Direferensikan oleh `social_comments.social_user_id`.

Catatan database manager:

- Unique constraint ada pada `(platform, username)`.
- Saat data user belum lengkap, komentar tetap bisa disimpan dengan `social_user_id = null`.

## Comment Enrichment

### `social_comment_enrichments`

Fungsi:

- Menyimpan hasil sentiment, emotion, dan embedding untuk satu komentar.
- Menjadi source data analitik level komentar.
- Mendukung retry per step karena setiap step punya status dan error sendiri.

Data utama:

- `comment_id`: FK ke `social_comments`.
- `sentiment`: `POSITIVE`, `NEUTRAL`, atau `NEGATIVE`.
- `sentiment_score`: confidence sentiment, rentang `0..1`.
- `sentiment_model`: model sentiment yang dipakai.
- `sentiment_status`: `PENDING`, `PROCESSING`, `DONE`, atau `FAILED`.
- `sentiment_error_message`: error khusus step sentiment.
- `emotion`: label emotion hasil mapping, termasuk `NEUTRAL` synthetic jika confidence rendah.
- `emotion_score`: confidence emotion, rentang `0..1`.
- `emotion_model`: model emotion yang dipakai.
- `emotion_status`: `PENDING`, `PROCESSING`, `DONE`, atau `FAILED`.
- `emotion_error_message`: error khusus step emotion.
- `embedding`: array `double precision` untuk representasi komentar.
- `embedding_model`: model embedding komentar.
- `embedding_status`: `PENDING`, `PROCESSING`, `DONE`, atau `FAILED`.
- `embedding_error_message`: error khusus step embedding.
- `enrichment_version`: versi logic comment enrichment.
- `processed_at`, `created_at`, `updated_at`.

Relasi:

- `comment_id` mengarah ke `social_comments(id)` dengan `on delete cascade`.

Catatan database manager:

- Unique constraint ada pada `comment_id`, jadi satu komentar hanya punya satu row enrichment aktif.
- Kandidat Job 6 hanya komentar dengan `comment_text is not null` dan `btrim(comment_text) <> ''`.
- Index per status step membantu pencarian kandidat retry/pending.
- Kolom `embedding` bisa besar. Perhitungkan ukuran backup dan storage seperti pada embedding content.

### `comment_enrichment_jobs`

Fungsi:

- Audit runtime Job 6 comment enrichment.
- Menyimpan progress global untuk run manual dan auto pipeline.

Data utama:

- `job_id`: UUID primary key job.
- `celery_task_id`: ID task Celery.
- `platform`: platform job.
- `run_mode`: `AUTO` atau `MANUAL`.
- `status`: `QUEUED`, `RUNNING`, `SUCCEEDED`, atau `FAILED`.
- `current_step`: `sentiment`, `emotion`, `embedding`, atau `completed`.
- `requested_steps`: daftar step yang diminta.
- `max_items`: limit kandidat dalam satu run.
- `force_reprocess`, `retry_failed`: mode pemrosesan ulang.
- `selected_count`, `processed_count`, `failed_count`, `progress_percentage`.
- `payload_json`, `result_json`, `error_message`.
- `started_at`, `finished_at`, `duration`, `created_at`, `updated_at`.

Relasi:

- Tidak memiliki FK langsung ke `pipeline_runs`; hubungan auto pipeline dicatat melalui `pipeline_runs.job_type = 'comment_enrichment'` dan payload/job metadata.

Catatan database manager:

- Unique index parsial menjaga hanya satu job berstatus `QUEUED` atau `RUNNING`.
- Row `RUNNING` terlalu lama biasanya bisa ditandai stale oleh aplikasi sebelum job baru dibuat.

## Content Enrichment

### `content_enrichment_configs`

Fungsi:

- Menyimpan kombinasi model provider, model name, dan prompt version yang dipakai enrichment.
- Tabel ini sebelumnya bernama `social_content_enrichment_configs`.

Data utama:

- `id`: primary key.
- `model_provider`: provider LLM.
- `model_name`: nama model.
- `prompt_version`: versi prompt.

Relasi:

- Direferensikan oleh `social_content_enrichments.config_id`.

Catatan database manager:

- Unique constraint ada pada `(model_provider, model_name, prompt_version)`.
- Tabel ini membantu audit hasil enrichment ketika model/prompt berubah.

### `social_content_enrichments`

Fungsi:

- Menyimpan hasil content enrichment LLM untuk satu content.
- Setelah migration `20260730_0063`, tabel ini dijaga menjadi satu row per `social_content_id`.

Data utama:

- `social_content_id`: content yang diproses.
- `config_id`: konfigurasi model/prompt yang dipakai.
- `enrichment_status`: `PENDING`, `PROCESSING`, `DONE`, `FAILED`, atau `SKIPPED`.
- `should_enrich`: apakah content relevan untuk analitik.
- `skip_reason`: alasan skip untuk content tidak relevan.
- `primary_topic`, `subtopic`: klasifikasi topik.
- `main_entity`, `main_event`, `location`, `event_date`: metadata event yang dipakai portal analytics dan issue detection.
- `input_text_hash`: hash teks input.
- `input_token_count`, `output_token_count`: pemakaian token.
- `error_message`: error LLM/parser.
- `processed_at`, `created_at`, `updated_at`.

Relasi:

- `social_content_id` mengarah ke `social_contents(id)` dengan `on delete cascade`.
- `config_id` mengarah ke `content_enrichment_configs(id)`.

Catatan database manager:

- Unique constraint aktif: satu row per `social_content_id`.
- Row `PROCESSING` yang terlalu lama biasanya bisa diklaim ulang oleh aplikasi setelah dianggap stale.
- Portal analytics memakai `primary_topic`, `main_entity`, `location`, dan `should_enrich` dari tabel ini.

## Issue Detection

### `social_content_embeddings`

Fungsi:

- Menyimpan embedding vector per content untuk issue detection.

Data utama:

- `social_content_id`: content sumber.
- `embedding_model`: model embedding.
- `embedding_version`: versi representasi embedding.
- `embedding_status`: `PENDING`, `PROCESSING`, `COMPLETED`, atau `FAILED`.
- `embedding`: array `double precision`.
- `error_message`, `processed_at`, `created_at`, `updated_at`.

Relasi:

- `social_content_id` mengarah ke `social_contents(id)` dengan `on delete cascade`.

Catatan database manager:

- Unique constraint ada pada `(social_content_id, embedding_model, embedding_version)`.
- Kolom `embedding` bisa besar karena menyimpan array numerik. Perhitungkan ukuran backup dan storage.
- Content siap assignment hanya jika embedding `COMPLETED` dan `embedding` tidak null.

### `social_content_issue_assignments`

Fungsi:

- Menyimpan status assignment content ke issue untuk tiap `assignment_version`.

Data utama:

- `social_content_id`: content yang diassign.
- `assignment_version`: versi logic assignment.
- `assignment_status`: `PENDING`, `ASSIGNED`, `LOW_CONFIDENCE`, atau `FAILED`.
- `issue_id`: issue tujuan bila assigned.
- `similarity`: skor similarity.
- `similarity_source`: sumber skor, misalnya centroid issue atau cluster centroid.
- `event_consistency_status`, `event_consistency_reasons`: guard konsistensi event.
- `relation_type`: `CORE_EVENT`, `RELATED_UPDATE`, `LOW_CONFIDENCE`, atau `REJECTED`.
- `shared_case_anchors`: anchor yang sama antara content dan issue.
- `assignment_reason`: alasan assignment.
- `cluster_id`, `cluster_probability`, `cluster_outlier_score`, `cluster_retry_count`: metadata clustering.
- `assigned_at`, `created_at`, `updated_at`.

Relasi:

- `social_content_id` mengarah ke `social_contents(id)` dengan `on delete cascade`.
- `issue_id` mengarah ke `social_issues(id)` dengan `on delete set null`.

Catatan database manager:

- Unique constraint ada pada `(social_content_id, assignment_version)`.
- Content dianggap member issue hanya jika `assignment_status = 'ASSIGNED'` dan `issue_id` tidak null.
- `LOW_CONFIDENCE` bukan error final; aplikasi masih bisa melakukan retry clustering selama `cluster_retry_count` belum melewati limit.
- Normal pipeline tidak silently overwrite content yang sudah `ASSIGNED` ke issue berbeda. Reassignment eksplisit hanya dilakukan saat `force_reprocess`.

### `social_issues`

Fungsi:

- Menyimpan issue operasional yang terbentuk dari cluster content.
- Menjadi entitas utama yang dipantau di halaman issue detection.

Data utama:

- `id`: primary key issue.
- `name`: nama issue.
- `issue_scope`: `SPECIFIC_EVENT`, `ONGOING_CASE`, `EVENT_SERIES`, atau `GENERAL_ISSUE`.
- `primary_topic`, `subtopic`: klasifikasi topik issue.
- `centroid_embedding`: centroid embedding member issue.
- `canonical_embedding`: embedding representasi canonical issue.
- `event_type`, `main_entity`, `related_entities`, `location`, `primary_location`, `locations`.
- `event_date`, `event_start_date`, `event_end_date`.
- `canonical_event_summary`: ringkasan event canonical.
- `status`: `ACTIVE`, `COOLING_DOWN`, `CLOSED`, `MERGED`, `SPLIT`, atau `DELETED`.
- `merged_into_issue_id`: issue survivor saat status `MERGED`.
- `first_seen_at`, `last_seen_at`.
- `content_count`, `member_count`.
- `prompt_version`, `created_at`, `updated_at`.

Relasi:

- Direferensikan oleh `social_content_issue_assignments.issue_id`.
- Direferensikan oleh `social_issue_cluster_snapshots.generated_issue_id`.
- Direferensikan oleh `social_issue_merge_history.survivor_issue_id` dan `source_issue_id`.
- Self-reference melalui `merged_into_issue_id`.

Catatan database manager:

- Issue dihapus secara soft delete dengan status `DELETED`; jangan hard delete kecuali ada kebutuhan retensi khusus.
- Issue source merge tidak dihapus, tetapi status menjadi `MERGED` dan `merged_into_issue_id` menunjuk survivor.
- Assignment normal dan merge kandidat terutama memakai issue `ACTIVE`.
- Embedding issue juga bisa besar karena disimpan sebagai array numerik.

### `social_issue_metrics`

Fungsi:

- Menyimpan hasil precomputed growth, momentum, dan priority score issue.
- Menjadi source of truth sorting issue untuk API list public dan admin.
- Menghindari agregasi berat saat user membuka halaman issue.

Data utama:

- `issue_id`: issue yang dihitung.
- `platform`: platform issue.
- `current_window_count`: jumlah content assigned dalam current growth window.
- `previous_window_count`: jumlah content assigned dalam previous growth window.
- `absolute_growth`: selisih current window terhadap previous window.
- `growth_rate`: rasio growth dengan baseline floor.
- `growth_level`: `RAPID`, `RISING`, `STABLE`, atau `DECLINING`.
- `growth_score`, `volume_score`, `engagement_score`, `recency_score`: komponen ranking.
- `current_window_engagement`: engagement content dalam current growth window.
- `priority_score`: skor final untuk ranking recommended.
- `calculated_at`, `created_at`, `updated_at`.

Relasi:

- `issue_id` mengarah ke `social_issues(id)` dengan `on delete cascade`.

Catatan database manager:

- Primary key gabungan ada pada `(issue_id, platform)`.
- Tabel ini di-refresh oleh Job 7 `issue_metrics_refresh`, bukan oleh query halaman.
- Timestamp content yang dipakai adalah `published_at`, dengan fallback eksplisit ke `created_at`.
- Default window metric adalah `ISSUE_GROWTH_WINDOW_HOURS=6`.
- Jika metric belum tersedia untuk issue baru, issue masih tersimpan di `social_issues`; ranking terbaik akan lengkap setelah refresh berikutnya sukses.

### `social_issue_cluster_runs`

Fungsi:

- Menyimpan satu run cluster preview untuk issue detection.

Data utama:

- `id`: UUID run.
- `platform`, `embedding_model`, `embedding_version`, `assignment_version`.
- `backfill_mode`: apakah run memakai mode histori/backfill.
- `range_start`, `range_end`: window waktu kandidat.
- `status`: `READY`, `GENERATING`, `GENERATED`, `COMMITTED`, atau `FAILED`.
- `cluster_count`, `content_count`.
- `source_job_id`: link ke job issue detection.
- `payload_json`: parameter run.

Relasi:

- Direferensikan oleh `social_issue_cluster_snapshots.cluster_run_id`.

Catatan database manager:

- Satu run dapat punya banyak snapshot cluster.
- `COMMITTED` berarti preview run sudah diproses/ditutup dari sisi generate normal.

### `social_issue_cluster_snapshots`

Fungsi:

- Menyimpan cluster preview yang muncul di tab Cluster Preview.

Data utama:

- `cluster_run_id`: run asal.
- `cluster_id`: id cluster dalam run.
- `primary_topic`, `subtopic`: topik cluster.
- `status`: `PREVIEW`, `GENERATING`, `GENERATED`, `REJECTED`, `FAILED`, `ALREADY_PREVIEWED`, `PREVIOUSLY_REJECTED`, atau `ALREADY_PROCESSED`.
- `generated_issue_id`: issue hasil generate bila berhasil.
- `rejection_reason`: alasan LLM/validator menolak cluster.
- Metrik kualitas: `mean_pairwise_similarity`, `min_pairwise_similarity`, `p10_pairwise_similarity`, `cluster_diameter`, `detected_subcluster_count`.

Relasi:

- `cluster_run_id` mengarah ke `social_issue_cluster_runs(id)` dengan `on delete cascade`.
- `generated_issue_id` mengarah ke `social_issues(id)` dengan `on delete set null`.
- Direferensikan oleh `social_issue_cluster_snapshot_members.cluster_snapshot_id`.

Catatan database manager:

- Unique constraint ada pada `(cluster_run_id, cluster_id)`.
- `rejection_reason` penting untuk membedakan cluster yang gagal teknis dengan cluster yang validasi isunya memang ditolak.

### `social_issue_cluster_snapshot_members`

Fungsi:

- Menyimpan member content untuk tiap snapshot cluster.

Data utama:

- `cluster_snapshot_id`: snapshot cluster.
- `social_content_id`: content member.
- `embedding`: embedding content saat snapshot dibuat.
- `caption_clean`, `author_username`, `published_at`: salinan data content untuk preview.
- `primary_topic`, `subtopic`: topik member.
- `cluster_probability`, `cluster_outlier_score`: metrik HDBSCAN/cluster.

Relasi:

- `cluster_snapshot_id` mengarah ke `social_issue_cluster_snapshots(id)` dengan `on delete cascade`.
- `social_content_id` mengarah ke `social_contents(id)` dengan `on delete cascade`.

Catatan database manager:

- Tabel ini menyimpan salinan `embedding` dan `caption_clean`; ukurannya bisa besar.
- Unique constraint ada pada `(cluster_snapshot_id, social_content_id)`.

### `social_issue_merge_history`

Fungsi:

- Audit keputusan merge antar issue.

Data utama:

- `survivor_issue_id`: issue yang dipertahankan.
- `source_issue_id`: issue yang digabung atau dibandingkan.
- `decision`: `AUTO_MERGE`, `MERGE_CANDIDATE`, atau `DO_NOT_MERGE`.
- `merge_score`: skor merge.
- `shared_case_anchors`: anchor yang sama.
- `conflict_reasons`: alasan konflik.
- `reason`: penjelasan keputusan.
- `created_at`.

Relasi:

- `survivor_issue_id` dan `source_issue_id` mengarah ke `social_issues(id)`.

Catatan database manager:

- `DO_NOT_MERGE` menjadi guard agar pair yang sama tidak auto-merge pada run berikutnya.
- Pair diperlakukan unordered oleh service, sehingga keputusan `(A, B)` berlaku juga untuk `(B, A)` secara logika aplikasi.
- Tabel ini hanya untuk merge issue-to-issue. Reuse cluster/micro-cluster ke issue existing dicatat di `social_issue_cluster_assignment_history`.

### `social_issue_cluster_assignment_history`

Fungsi:

- Audit keputusan cluster atau micro-cluster saat diarahkan ke issue.
- Memisahkan keputusan `REUSE_EXISTING`/`CREATE_NEW` dari histori merge issue.

Data utama:

- `cluster_run_id`: UUID run preview bila keputusan berasal dari cluster preview.
- `cluster_id`: id cluster atau micro-cluster.
- `cluster_source`: `CLUSTER` atau `MICRO_CLUSTER`.
- `candidate_issue_id`: issue existing kandidat yang dibandingkan.
- `final_issue_id`: issue akhir jika reuse/create berhasil.
- `decision`: `REUSE_EXISTING`, `CREATE_NEW`, `REJECTED`, atau `LOW_CONFIDENCE`.
- `similarity`, `canonical_similarity`, `centroid_similarity`: sinyal similarity kandidat.
- `event_consistency_status`, `event_consistency_reasons`: hasil SAME EVENT/event consistency gate.
- `shared_case_anchors`: anchor event/kasus yang sama.
- `assignment_version`, `created_at`.

Relasi:

- `cluster_run_id` mengarah ke `social_issue_cluster_runs(id)` dengan `on delete set null`.
- `candidate_issue_id` dan `final_issue_id` mengarah ke `social_issues(id)` dengan `on delete set null`.

Catatan database manager:

- Gunakan tabel ini untuk men-debug kenapa cluster reuse issue existing, membuat issue baru, atau turun menjadi low confidence.
- Untuk audit gabung dua issue existing, tetap gunakan `social_issue_merge_history`.

### `issue_detection_jobs`

Fungsi:

- Audit Celery job issue detection.
- Tabel ini sebelumnya bernama `social_issue_detection_jobs`.

Data utama:

- `job_id`: UUID primary key.
- `celery_task_id`: id task Celery.
- `platform`: platform job.
- `step`: step issue detection yang dijalankan.
- `status`: `RUNNING`, `SUCCEEDED`, `FAILED`, atau `RETRYING`.
- `payload_json`: input job.
- `result_json`: hasil ringkas.
- `error_message`: error teknis.
- `retry_count`, `input_token_count`, `output_token_count`.
- `started_at`, `finished_at`, `created_at`, `updated_at`.

Relasi:

- `social_issue_cluster_runs.source_job_id` dapat menunjuk job ini secara logis.

Catatan database manager:

- Penolakan cluster oleh LLM bukan selalu job error. Untuk job sukses, detail cluster yang ditolak bisa berada di `result_json.rejected_clusters`.
- Tabel ini cocok untuk audit dan troubleshooting, bukan source of truth issue.

## Nama Tabel Historis

Beberapa migration melakukan rename. Jika menemukan nama lama di catatan, log, atau dokumen lama, gunakan mapping berikut:

| Nama lama | Nama aktif |
| --- | --- |
| `instagram_accounts` | `social_source_accounts` |
| `instagram_target_accounts` | `social_target_accounts` |
| `instagram_extraction_configs` | `content_crawl_configs` melalui nama transisi `social_extraction_configs` |
| `social_extraction_configs` | `content_crawl_configs` |
| `social_extraction_jobs` | `content_crawl_jobs` |
| `social_pipeline_statuses` | `pipeline_statuses` |
| `social_pipeline_executions` | `pipeline_runs` |
| `social_content_enrichment_configs` | `content_enrichment_configs` |
| `issues` | `social_issues` |
| `social_issue_detection_jobs` | `issue_detection_jobs` |

## Catatan Operasional Untuk Database Manager

### Tabel yang berpotensi besar

- `social_contents`: fact table post/content utama.
- `social_comments`: bisa tumbuh paling cepat karena comment crawl.
- `social_comment_enrichments`: satu row per komentar yang diproses Job 6, termasuk embedding komentar.
- `social_content_embeddings`: menyimpan vector per content.
- `social_issue_cluster_snapshot_members`: menyimpan salinan embedding dan caption untuk preview.
- `pipeline_runs`, `content_crawl_jobs`, `comment_enrichment_jobs`, `issue_detection_jobs`: audit runtime yang bertambah setiap run.

### Cleanup yang relatif aman setelah policy retensi jelas

- `app_refresh_tokens` yang expired dan revoked.
- `content_crawl_jobs`, `pipeline_runs`, `comment_enrichment_jobs`, dan `issue_detection_jobs` lama setelah kebutuhan audit terpenuhi.
- Cluster preview lama di `social_issue_cluster_runs` akan cascade ke snapshots dan members jika run dihapus, tetapi pastikan tidak ada kebutuhan audit/preview.

### Data yang sebaiknya tidak di-hard-delete sembarangan

- `social_contents`, karena menjadi induk comments, comment enrichments melalui comments, content enrichment, embeddings, assignments, dan snapshot members.
- `social_issues`, karena merge/delete memakai soft-state untuk audit.
- `social_target_accounts`, karena histori content dan pipeline memakai id target.
- `app_users`, kecuali memang ingin menghapus refresh token user via cascade.

### Query join yang sering dipakai

Content dengan enrichment terbaru:

```sql
select
    c.id,
    c.platform,
    c.author_username,
    c.published_at,
    c.caption_clean,
    e.enrichment_status,
    e.should_enrich,
    e.primary_topic,
    e.subtopic,
    e.main_entity,
    e.location
from social_contents c
left join social_content_enrichments e
    on e.social_content_id = c.id
where c.platform = 'instagram'
order by c.published_at desc nulls last, c.id desc
limit 100;
```

Komentar dengan comment enrichment:

```sql
select
    c.id as comment_id,
    c.content_id,
    c.username,
    c.comment_text,
    e.sentiment,
    e.sentiment_status,
    e.emotion,
    e.emotion_status,
    e.embedding_status,
    e.enrichment_version,
    e.processed_at
from social_comments c
left join social_comment_enrichments e
    on e.comment_id = c.id
where c.platform = 'instagram'
  and c.comment_text is not null
  and btrim(c.comment_text) <> ''
order by c.id desc
limit 100;
```

Member issue aktif:

```sql
select
    si.id as issue_id,
    si.name,
    si.status,
    ass.social_content_id,
    ass.similarity,
    c.content_url,
    c.published_at
from social_issues si
join social_content_issue_assignments ass
    on ass.issue_id = si.id
   and ass.assignment_status = 'ASSIGNED'
join social_contents c
    on c.id = ass.social_content_id
where si.status = 'ACTIVE'
  and ass.assignment_version = 'issue-assignment-v1'
order by si.last_seen_at desc, c.published_at desc nulls last;
```

Pipeline cycle:

```sql
select
    cycle_id,
    job_type,
    status,
    target_account,
    started_at,
    finished_at,
    error_message
from pipeline_runs
where cycle_id is not null
order by cycle_id, created_at;
```

Job issue detection terbaru:

```sql
select
    job_id,
    step,
    status,
    retry_count,
    started_at,
    finished_at,
    error_message,
    result_json
from issue_detection_jobs
order by started_at desc
limit 20;
```

Job comment enrichment terbaru:

```sql
select
    job_id,
    run_mode,
    status,
    current_step,
    requested_steps,
    selected_count,
    processed_count,
    failed_count,
    progress_percentage,
    started_at,
    finished_at,
    error_message
from comment_enrichment_jobs
order by coalesce(started_at, created_at) desc
limit 20;
```

### Indikator data macet

- `social_content_enrichments.enrichment_status = 'PROCESSING'` dengan `updated_at` lama.
- `social_comment_enrichments.sentiment_status`, `emotion_status`, atau `embedding_status = 'PROCESSING'` dengan `updated_at` lama.
- `social_content_embeddings.embedding_status = 'PROCESSING'` dengan `updated_at` lama.
- `comment_enrichment_jobs.status in ('QUEUED', 'RUNNING')` terlalu lama.
- `content_crawl_jobs.status in ('queued', 'running')` terlalu lama.
- `pipeline_runs.status in ('queued', 'pending', 'running')` terlalu lama.
- `app_auth_login_throttles.locked_until > now()` untuk user/IP yang tidak bisa login.

## Referensi Dokumen Terkait

- `docs/content-ai-issue-data.md`: walkthrough detail bentuk data crawling, AI enrichment, comment enrichment, issue detection, dan contoh row.
- `docs/crawling-flow-instagram.md`: detail pipeline crawling dan scheduling Job 1-3.
- `docs/content-enrichment.md`: detail Job 4 content enrichment.
- `docs/issue-detection.md`: detail Job 5 issue detection, clustering, assignment, dan merge.
- `docs/comment-enrichment.md`: detail Job 6 comment enrichment, provider ONNX, dan lifecycle runtime.
- `docs/portal.md`: mapping endpoint analytics portal ke data `social_contents` dan `social_content_enrichments`.
- `docs/auth-security.md`: detail auth, refresh token, dan login throttle.
