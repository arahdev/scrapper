# Content, AI Enrichment, Comment Enrichment, dan Issue Detection Data

Dokumen ini khusus membahas bentuk data untuk tiga area yang paling sering dilihat database manager:

- hasil crawling content dan komentar
- hasil AI enrichment
- hasil comment enrichment
- hasil issue detection

Contoh data di bawah adalah fiktif, tetapi mengikuti bentuk kolom yang dipakai aplikasi. Nilai embedding dipendekkan karena real value berupa array numerik panjang.

## Gambaran Relasi

```text
social_target_accounts
        |
        v
social_contents
        |-> social_comments
        |      |-> social_user
        |      `-> social_comment_enrichments
        |
        `-> social_content_enrichments
                  |
                  v
           social_content_embeddings
                  |
                  v
      social_content_issue_assignments
                  |
                  v
            social_issues
                  |
                  v
         social_issue_metrics
```

Tabel audit dan cluster preview berada di samping flow utama:

```text
comment_enrichment_jobs

issue_detection_jobs
        |
        v
social_issue_cluster_runs
        |
        v
social_issue_cluster_snapshots
        |
        v
social_issue_cluster_snapshot_members

social_issues <-> social_issue_merge_history
```

## Contoh Kasus

Satu akun media Instagram dicrawl. Worker menemukan post tentang putusan kasus tambang di Jakarta. Post itu lalu:

1. masuk ke `social_contents`
2. komentarnya masuk ke `social_comments`
3. caption bersih dianalisis oleh AI dan hasilnya masuk ke `social_content_enrichments`
4. issue detection membuat embedding di `social_content_embeddings`
5. content diassign ke issue di `social_content_issue_assignments`
6. issue operasional tersimpan di `social_issues`
7. issue metrics refresh menghitung ranking issue ke `social_issue_metrics`
8. komentar yang punya teks dianalisis untuk sentiment, emotion, dan embedding komentar di `social_comment_enrichments`

## 1. Hasil Crawling Content

### `social_contents`

Fungsi:

- Menjadi tabel utama hasil crawl post/content.
- Satu row mewakili satu post/reel/thread/content sosial.
- Dipakai sebagai source utama untuk analytics, enrichment, dan issue detection.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `101` | ID internal content |
| `platform` | `instagram` | Platform sumber |
| `target_account_id` | `12` | Target account yang dicrawl |
| `external_id` | `IG-Cx9Abc123` | ID unik lintas platform |
| `shortcode` | `Cx9Abc123` | Shortcode post dari platform |
| `content_url` | `https://www.instagram.com/p/Cx9Abc123/` | URL content |
| `content_type` | `post` | Jenis content |
| `media_type` | `carousel` | Jenis media |
| `author_username` | `contohmedia` | Username pembuat post |
| `caption` | `BREAKING: Pengadilan ... #news` | Caption mentah hasil crawl |
| `caption_clean` | `Pengadilan memutus kasus tambang di Jakarta ...` | Caption yang sudah dibersihkan |
| `like_count` | `1240` | Jumlah like |
| `comment_count` | `86` | Jumlah komentar dari metadata post |
| `share_count` | `17` | Jumlah share bila tersedia |
| `view_count` | `null` | View count bila tersedia |
| `repost_count` | `0` | Repost count bila tersedia |
| `published_at` | `2026-08-18 10:15:00+07` | Waktu post dipublikasikan |
| `detail_status` | `DONE` | Detail post sudah dicrawl |
| `comment_status` | `DONE` | Komentar sudah dicrawl sesuai aturan |
| `comments_collected_count` | `80` | Komentar yang berhasil tersimpan |
| `is_engagement_final` | `true` | Engagement dianggap final untuk pipeline |
| `maturity_status` | `MATURE` | Content sudah cukup umur untuk crawl komentar |

Contoh bentuk SQL row:

```sql
insert into social_contents (
    id,
    platform,
    target_account_id,
    external_id,
    shortcode,
    content_url,
    content_type,
    media_type,
    author_username,
    caption,
    caption_clean,
    like_count,
    comment_count,
    share_count,
    repost_count,
    published_at,
    detail_status,
    comment_status,
    comments_collected_count,
    is_engagement_final,
    maturity_status
) values (
    101,
    'instagram',
    12,
    'IG-Cx9Abc123',
    'Cx9Abc123',
    'https://www.instagram.com/p/Cx9Abc123/',
    'post',
    'carousel',
    'contohmedia',
    'BREAKING: Pengadilan memutus kasus tambang di Jakarta. #news',
    'Pengadilan memutus kasus tambang di Jakarta.',
    1240,
    86,
    17,
    0,
    '2026-08-18 10:15:00+07',
    'DONE',
    'DONE',
    80,
    true,
    'MATURE'
);
```

Cara membaca data:

- `caption` adalah hasil mentah dari platform.
- `caption_clean` adalah input utama untuk AI enrichment dan issue detection.
- `detail_status = DONE` berarti detail post sudah berhasil diproses.
- `comment_status = DONE` berarti proses crawl komentar selesai menurut aturan pipeline, bukan berarti semua komentar platform pasti 100 persen berhasil diambil.
- `comment_count` berasal dari metadata platform, sedangkan `comments_collected_count` adalah jumlah komentar yang benar-benar masuk database.

### `social_comments`

Fungsi:

- Menyimpan komentar dari content.
- Satu row mewakili satu komentar atau reply.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `9001` | ID internal komentar |
| `platform` | `instagram` | Platform komentar |
| `content_id` | `101` | Link ke `social_contents.id` |
| `comment_external_id` | `IG-178991122` | ID komentar dari platform setelah normalisasi |
| `parent_comment_id` | `null` | Null jika komentar utama, terisi jika reply |
| `username` | `warga_jkt` | Username komentator |
| `social_user_id` | `501` | Link ke `social_user.id` bila ada |
| `comment_text` | `Semoga kasusnya transparan.` | Isi komentar |
| `like_count` | `12` | Like komentar |
| `reply_count` | `2` | Jumlah reply |
| `commented_at` | `2026-08-18 11:04:00+07` | Waktu komentar |
| `comment_url` | `https://www.instagram.com/p/Cx9Abc123/c/178991122/` | URL komentar bila tersedia |

Contoh bentuk data:

```text
id      = 9001
content = 101 -> social_contents.id
text    = "Semoga kasusnya transparan."
user    = warga_jkt -> social_user.id 501
```

Cara membaca data:

- `content_id` adalah penghubung utama ke post.
- `comment_external_id` unik per content.
- Jika `social_user_id` null, komentar tetap valid. Artinya normalisasi user belum tersedia atau username kosong.
- Job 3 tidak menyimpan row komentar jika `comment_text` kosong, `null`, atau hanya whitespace.

### `social_user`

Fungsi:

- Menyimpan user sosial yang muncul dari komentar.
- Menghindari pengulangan metadata user di setiap komentar.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `501` | ID internal user sosial |
| `platform` | `instagram` | Platform user |
| `username` | `warga_jkt` | Username unik per platform |
| `username_picture_url` | `https://cdn.example/avatar.jpg` | Avatar bila tersedia |

Cara membaca data:

- `social_user` bukan user aplikasi. User aplikasi ada di `app_users`.
- Row ini berasal dari data publik platform sosial yang ditemukan saat crawl komentar.

## 2. Content AI Enrichment

AI enrichment membaca `social_contents.caption_clean`. Output-nya disimpan di `social_content_enrichments`.

### `content_enrichment_configs`

Fungsi:

- Menyimpan kombinasi provider, model, dan prompt version.
- Berguna untuk audit ketika hasil AI berubah karena model/prompt berubah.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `3` | ID konfigurasi enrichment |
| `model_provider` | `openai-compatible` | Provider LLM |
| `model_name` | `MiniMax-M2.7-highspeed` | Model yang dipakai |
| `prompt_version` | `content-enrichment-v1` | Versi prompt |

### `social_content_enrichments`

Fungsi:

- Menyimpan hasil AI enrichment per content.
- Saat ini satu `social_content_id` hanya punya satu row enrichment aktif.

Contoh row content relevan:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `7001` | ID enrichment |
| `social_content_id` | `101` | Content yang dianalisis |
| `config_id` | `3` | Model/prompt yang dipakai |
| `enrichment_status` | `DONE` | AI berhasil memproses |
| `should_enrich` | `true` | Content relevan untuk analytics |
| `skip_reason` | `null` | Tidak diskip |
| `primary_topic` | `LAW_CRIME` | Topik utama |
| `subtopic` | `CORRUPTION_CASE` | Subtopik |
| `main_entity` | `Pengadilan Negeri Jakarta` | Entitas utama |
| `main_event` | `putusan kasus tambang` | Event utama versi ringkas |
| `location` | `Jakarta` | Lokasi utama |
| `event_date` | `2026-08-18` | Tanggal event |
| `input_text_hash` | `a1b2c3...` | Hash input |
| `input_token_count` | `148` | Token input LLM |
| `output_token_count` | `72` | Token output LLM |
| `processed_at` | `2026-08-18 12:01:30+07` | Waktu selesai diproses |

Contoh bentuk SQL row:

```sql
insert into social_content_enrichments (
    id,
    social_content_id,
    config_id,
    enrichment_status,
    should_enrich,
    skip_reason,
    primary_topic,
    subtopic,
    main_entity,
    main_event,
    location,
    event_date,
    input_text_hash,
    input_token_count,
    output_token_count,
    processed_at
) values (
    7001,
    101,
    3,
    'DONE',
    true,
    null,
    'LAW_CRIME',
    'CORRUPTION_CASE',
    'Pengadilan Negeri Jakarta',
    'putusan kasus tambang',
    'Jakarta',
    '2026-08-18',
    'a1b2c3d4e5f6',
    148,
    72,
    '2026-08-18 12:01:30+07'
);
```

Contoh row content yang diskip:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `social_content_id` | `102` | Content lain |
| `enrichment_status` | `SKIPPED` | AI memutuskan tidak lanjut analitik |
| `should_enrich` | `false` | Tidak relevan |
| `skip_reason` | `COMMERCIAL` | Konten promosi/komersial |
| `primary_topic` | `null` | Harus null jika skipped |
| `subtopic` | `null` | Harus null jika skipped |
| `main_entity` | `null` | Harus null jika skipped |
| `main_event` | `null` | Harus null jika skipped |

Cara membaca data:

- `DONE + should_enrich = true` berarti content masuk kandidat analytics dan issue detection.
- `SKIPPED + should_enrich = false` berarti content tidak dipakai untuk issue detection.
- `FAILED` berarti ada error teknis/parse/LLM dan dapat diproses ulang.
- `PROCESSING` terlalu lama biasanya dianggap stale oleh aplikasi dan bisa diklaim ulang.

## 3. Comment Enrichment

Comment enrichment membaca `social_comments.comment_text`. Output-nya disimpan di `social_comment_enrichments`.

Job ini hanya memilih komentar dengan teks nyata:

```sql
c.comment_text is not null
and btrim(c.comment_text) <> ''
```

### `social_comment_enrichments`

Fungsi:

- Menyimpan hasil enrichment per komentar.
- Satu `comment_id` hanya punya satu row enrichment.
- Setiap step punya status independen agar retry bisa dilakukan per step.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `9101` | ID enrichment komentar |
| `comment_id` | `9001` | Link ke `social_comments.id` |
| `sentiment` | `POSITIVE` | Label sentiment: `POSITIVE`, `NEUTRAL`, atau `NEGATIVE` |
| `sentiment_score` | `0.8712` | Confidence sentiment |
| `sentiment_model` | `tyqiangz/indobert-lite-large-p2-smsa` | Model sentiment |
| `sentiment_status` | `DONE` | Status step sentiment |
| `emotion` | `JOY` | Label emotion hasil mapping |
| `emotion_score` | `0.7344` | Confidence emotion |
| `emotion_model` | `celine/emotion-detection_indobenchmark-indobert-lite-base-p1` | Model emotion |
| `emotion_status` | `DONE` | Status step emotion |
| `embedding_model` | `intfloat/multilingual-e5-small` | Model embedding komentar |
| `embedding_status` | `DONE` | Status step embedding |
| `embedding` | `[0.018, -0.012, ..., 0.031]` | Vector embedding komentar, dipendekkan |
| `enrichment_version` | `comment-enrichment-v2` | Versi logic enrichment komentar |
| `processed_at` | `2026-08-18 12:08:00+07` | Waktu terakhir step selesai |

Contoh bentuk SQL row:

```sql
insert into social_comment_enrichments (
    comment_id,
    sentiment,
    sentiment_score,
    sentiment_model,
    sentiment_status,
    emotion,
    emotion_score,
    emotion_model,
    emotion_status,
    embedding,
    embedding_model,
    embedding_status,
    enrichment_version,
    processed_at
) values (
    9001,
    'POSITIVE',
    0.8712,
    'tyqiangz/indobert-lite-large-p2-smsa',
    'DONE',
    'JOY',
    0.7344,
    'celine/emotion-detection_indobenchmark-indobert-lite-base-p1',
    'DONE',
    array[0.018, -0.012, 0.031]::double precision[],
    'intfloat/multilingual-e5-small',
    'DONE',
    'comment-enrichment-v2',
    '2026-08-18 12:08:00+07'
);
```

Cara membaca data:

- Status step adalah `PENDING`, `PROCESSING`, `DONE`, atau `FAILED`.
- `sentiment_error_message`, `emotion_error_message`, dan `embedding_error_message` menyimpan error per step.
- `NEUTRAL` pada emotion bisa berasal dari threshold synthetic jika confidence emotion asli terlalu rendah.
- `embedding` komentar bisa besar seperti embedding content, jadi perhatikan ukuran backup/storage.

### `comment_enrichment_jobs`

Fungsi:

- Audit job global Comment Enrichment.
- Mencatat progress run manual dan auto pipeline.
- Menjaga agar hanya satu job queued/running aktif pada satu waktu.

Contoh row sukses:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `job_id` | `6c1d0000-1111-4444-9999-120000000003` | ID job |
| `celery_task_id` | `celery-comment-123` | ID task Celery |
| `platform` | `instagram` | Platform |
| `run_mode` | `AUTO` | `AUTO` atau `MANUAL` |
| `status` | `SUCCEEDED` | Status job |
| `current_step` | `completed` | Step terakhir |
| `requested_steps` | `{sentiment,emotion,embedding}` | Step yang diminta |
| `max_items` | `300` | Limit kandidat dalam run |
| `selected_count` | `300` | Komentar yang diklaim |
| `processed_count` | `300` | Komentar/step yang berhasil diproses |
| `failed_count` | `0` | Jumlah gagal |
| `progress_percentage` | `100.00` | Progress job |
| `result_json` | `{"processed": 300}` | Ringkasan hasil |

Cara membaca data:

- `FAILED` berarti job gagal secara teknis; cek `error_message`.
- Detail hasil per komentar tetap ada di `social_comment_enrichments`.
- Untuk retry, aplikasi bisa menjalankan ulang step gagal tanpa mengulang semua step yang sudah `DONE`.

## 4. Issue Detection

Issue detection hanya memakai content yang sudah selesai enrichment dan relevan:

```text
social_content_enrichments.enrichment_status = DONE
social_content_enrichments.should_enrich = true
primary_topic dan subtopic terisi
```

### `social_content_embeddings`

Fungsi:

- Menyimpan vector embedding dari content.
- Embedding dipakai untuk menghitung kedekatan semantik antar content dan issue.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `8001` | ID embedding |
| `social_content_id` | `101` | Content sumber |
| `embedding_status` | `COMPLETED` | Embedding berhasil dibuat |
| `embedding_model` | `intfloat/multilingual-e5-small` | Model embedding |
| `embedding_version` | `issue-embedding-v1` | Versi representasi |
| `embedding` | `[0.013, -0.021, ..., 0.044]` | Vector embedding, dipendekkan |
| `processed_at` | `2026-08-18 12:04:00+07` | Waktu selesai |

Cara membaca data:

- Content siap assignment jika `embedding_status = COMPLETED` dan `embedding` tidak null.
- Jika `embedding_status = FAILED`, cek `error_message`.
- Jika ada banyak model/version, aplikasi memilih sesuai config issue detection aktif.

### `social_issues`

Fungsi:

- Menyimpan issue operasional yang sudah terbentuk.
- Satu issue berisi kumpulan content yang membahas event/kasus yang sama.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `301` | ID issue |
| `name` | `Putusan kasus tambang Jakarta` | Nama issue untuk UI |
| `issue_scope` | `ONGOING_CASE` | Issue adalah kasus berjalan |
| `primary_topic` | `LAW_CRIME` | Topik utama |
| `subtopic` | `CORRUPTION_CASE` | Subtopik |
| `event_type` | `COURT_DECISION` | Tipe event |
| `main_entity` | `Pengadilan Negeri Jakarta` | Entitas utama |
| `related_entities` | `["Kejaksaan", "Perusahaan Tambang A"]` | Entitas terkait |
| `location` | `Jakarta` | Lokasi ringkas |
| `primary_location` | `Jakarta` | Lokasi utama canonical |
| `locations` | `["Jakarta"]` | Daftar lokasi |
| `event_date` | `2026-08-18` | Tanggal event utama |
| `event_start_date` | `2026-08-18` | Awal rentang event |
| `event_end_date` | `2026-08-18` | Akhir rentang event |
| `canonical_event_summary` | `Pengadilan memutus kasus tambang di Jakarta.` | Ringkasan canonical |
| `status` | `ACTIVE` | Issue masih aktif |
| `first_seen_at` | `2026-08-18 10:15:00+07` | Content pertama yang terlihat |
| `last_seen_at` | `2026-08-18 12:10:00+07` | Update terakhir |
| `content_count` | `4` | Jumlah content menurut metadata issue |
| `member_count` | `4` | Jumlah member aktif |
| `prompt_version` | `issue-generation-v1` | Versi prompt issue generation |

Nilai `centroid_embedding` dan `canonical_embedding` tidak ditampilkan di tabel contoh karena berupa array panjang:

```text
centroid_embedding  = [0.018, -0.016, ..., 0.038]
canonical_embedding = [0.021, -0.014, ..., 0.041]
```

Cara membaca status issue:

- `ACTIVE`: issue masih bisa menerima content baru.
- `COOLING_DOWN`: issue mulai stale tetapi belum ditutup.
- `CLOSED`: issue lama yang tidak aktif.
- `MERGED`: issue sudah digabung ke issue lain.
- `DELETED`: soft delete dari UI/API.

### `social_content_issue_assignments`

Fungsi:

- Menyimpan hubungan content dengan issue.
- Inilah tabel yang menjawab pertanyaan "content ini masuk issue apa?"

Contoh row content berhasil assigned:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `8501` | ID assignment |
| `social_content_id` | `101` | Content yang diassign |
| `assignment_version` | `issue-assignment-v1` | Versi logic assignment |
| `assignment_status` | `ASSIGNED` | Content resmi menjadi member issue |
| `issue_id` | `301` | Link ke `social_issues.id` |
| `similarity` | `0.872341` | Kedekatan semantic |
| `similarity_source` | `NEW_ISSUE_CANONICAL_REPRESENTATION` | Basis similarity |
| `event_consistency_status` | `CONSISTENT` | Event cocok dengan issue |
| `event_consistency_reasons` | `["same_entity", "same_location", "same_event_date"]` | Alasan cocok |
| `relation_type` | `CORE_EVENT` | Content inti issue |
| `shared_case_anchors` | `["entity", "location", "event_date"]` | Anchor yang sama |
| `assignment_reason` | `Content membahas putusan kasus yang sama.` | Penjelasan assignment |
| `cluster_id` | `issue-assignment-v1:LAW_CRIME:CORRUPTION_CASE:cluster-7` | Cluster asal |
| `cluster_probability` | `0.943210` | Confidence cluster |
| `cluster_outlier_score` | `0.08` | Semakin tinggi biasanya makin outlier |
| `assigned_at` | `2026-08-18 12:08:00+07` | Waktu assignment |

Contoh row content belum assigned:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `social_content_id` | `103` | Content kandidat |
| `assignment_status` | `PENDING` | Belum masuk issue |
| `issue_id` | `null` | Belum punya issue |
| `similarity` | `null` | Belum dihitung atau belum cukup |

Contoh row low confidence:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `social_content_id` | `104` | Content kandidat |
| `assignment_status` | `LOW_CONFIDENCE` | Kandidat belum cukup kuat |
| `issue_id` | `null` | Tidak masuk issue |
| `similarity` | `0.612000` | Similarity belum cukup |
| `relation_type` | `LOW_CONFIDENCE` | Relasi lemah |
| `cluster_retry_count` | `1` | Sudah pernah ikut retry cluster |

Cara membaca data:

- Member issue valid: `assignment_status = 'ASSIGNED'` dan `issue_id` tidak null.
- Kandidat belum selesai: `assignment_status = 'PENDING'` dan `issue_id` null.
- Kandidat ambigu: `assignment_status = 'LOW_CONFIDENCE'`.
- Assignment bersifat versioned. Satu content hanya punya satu row per `assignment_version`.
- Normal pipeline memakai boundary cluster lebih dulu, lalu SAME EVENT validation di level cluster/micro-cluster sebelum `issue_id` terisi.

### `social_issue_metrics`

Fungsi:

- Menyimpan hasil precomputed growth dan priority issue.
- Dipakai untuk sorting issue list tanpa menghitung agregasi berat saat page dibuka.
- Di-refresh oleh Job 7 `issue_metrics_refresh` setelah Job 5 Global Issue Detection sukses.

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `issue_id` | `301` | Link ke `social_issues.id` |
| `platform` | `instagram` | Platform issue |
| `current_window_count` | `18` | Content assigned dalam current window |
| `previous_window_count` | `7` | Content assigned dalam previous window |
| `absolute_growth` | `11` | Selisih current terhadap previous |
| `growth_rate` | `1.5714` | Growth ratio dengan baseline floor |
| `growth_level` | `RISING` | Label growth issue |
| `growth_score` | `0.72` | Komponen skor growth |
| `volume_score` | `0.18` | Komponen skor volume |
| `engagement_score` | `0.41` | Komponen skor engagement |
| `recency_score` | `0.93` | Komponen skor recency |
| `current_window_engagement` | `4280` | Engagement content current window |
| `priority_score` | `0.61` | Skor final untuk ranking recommended |
| `calculated_at` | `2026-08-18 12:15:00+07` | Waktu metric dihitung |

Cara membaca data:

- Current dan previous window memakai durasi `ISSUE_GROWTH_WINDOW_HOURS`, default 6 jam.
- Timestamp utama content adalah `published_at`; jika kosong aplikasi memakai `created_at`.
- `growth_level` dapat bernilai `RAPID`, `RISING`, `STABLE`, atau `DECLINING`.
- `priority_score` dipakai untuk sort recommended bersama status issue dan `last_seen_at`.

## 5. Cluster Preview

Cluster preview dipakai saat issue detection menemukan calon issue, tetapi operator/LLM perlu memvalidasi sebelum issue dibuat.

### `social_issue_cluster_runs`

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `0b98d7f0-1111-4444-9999-120000000001` | ID run cluster |
| `platform` | `instagram` | Platform |
| `embedding_model` | `intfloat/multilingual-e5-small` | Model embedding |
| `embedding_version` | `issue-embedding-v1` | Versi embedding |
| `assignment_version` | `issue-assignment-v1` | Versi assignment |
| `backfill_mode` | `false` | Bukan backfill histori |
| `range_start` | `2026-08-17 00:00:00+07` | Awal window kandidat |
| `range_end` | `2026-08-18 23:59:59+07` | Akhir window kandidat |
| `status` | `GENERATED` | Cluster preview selesai dibuat |
| `cluster_count` | `3` | Jumlah cluster |
| `content_count` | `18` | Jumlah content kandidat |
| `source_job_id` | `5b9c...` | Job issue detection sumber |

### `social_issue_cluster_snapshots`

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `4101` | ID snapshot |
| `cluster_run_id` | `0b98d7f0-1111-4444-9999-120000000001` | Run asal |
| `cluster_id` | `issue-assignment-v1:LAW_CRIME:CORRUPTION_CASE:cluster-7` | ID cluster |
| `primary_topic` | `LAW_CRIME` | Topik cluster |
| `subtopic` | `CORRUPTION_CASE` | Subtopik |
| `status` | `GENERATED` | Sudah dibuat menjadi issue |
| `generated_issue_id` | `301` | Issue hasil generate |
| `mean_pairwise_similarity` | `0.812` | Rata-rata similarity antar member |
| `p10_pairwise_similarity` | `0.721` | Similarity bawah p10 |
| `cluster_diameter` | `0.318` | Sebaran cluster |
| `detected_subcluster_count` | `1` | Jumlah subcluster terdeteksi |
| `rejection_reason` | `null` | Tidak ditolak |

Contoh cluster ditolak:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `status` | `REJECTED` | Cluster ditolak |
| `generated_issue_id` | `null` | Tidak membuat issue |
| `rejection_reason` | `Campuran beberapa peristiwa berbeda dalam topik hukum.` | Alasan penolakan |

### `social_issue_cluster_snapshot_members`

Contoh row:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `9901` | ID member snapshot |
| `cluster_snapshot_id` | `4101` | Snapshot cluster |
| `social_content_id` | `101` | Content member |
| `embedding` | `[0.013, -0.021, ..., 0.044]` | Salinan embedding saat snapshot |
| `caption_clean` | `Pengadilan memutus kasus tambang di Jakarta.` | Salinan caption clean |
| `author_username` | `contohmedia` | Author content |
| `published_at` | `2026-08-18 10:15:00+07` | Waktu publish |
| `primary_topic` | `LAW_CRIME` | Topik member |
| `subtopic` | `CORRUPTION_CASE` | Subtopik member |
| `cluster_probability` | `0.943` | Probability cluster |
| `cluster_outlier_score` | `0.08` | Outlier score |

Cara membaca cluster preview:

- `social_issue_cluster_runs` = satu batch clustering.
- `social_issue_cluster_snapshots` = satu calon issue/cluster.
- `social_issue_cluster_snapshot_members` = daftar content di dalam calon issue tersebut.
- Jika snapshot `REJECTED`, lihat `rejection_reason`.

## 6. Audit Merge Issue

### `social_issue_merge_history`

Fungsi:

- Mencatat keputusan merge antar issue.
- Penting untuk audit kenapa dua issue digabung atau ditolak digabung.

Contoh row auto merge:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `id` | `1201` | ID audit |
| `survivor_issue_id` | `301` | Issue yang dipertahankan |
| `source_issue_id` | `299` | Issue yang digabung |
| `decision` | `AUTO_MERGE` | Langsung digabung |
| `merge_score` | `0.914210` | Skor merge |
| `shared_case_anchors` | `["entity", "location", "event_context"]` | Anchor yang sama |
| `conflict_reasons` | `[]` | Tidak ada konflik bermakna |
| `reason` | `Metadata event dan embedding menunjukkan kasus yang sama.` | Penjelasan |

Contoh row do not merge:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `survivor_issue_id` | `301` | Issue A |
| `source_issue_id` | `320` | Issue B |
| `decision` | `DO_NOT_MERGE` | Jangan digabung |
| `merge_score` | `0.402000` | Skor rendah atau konflik kuat |
| `conflict_reasons` | `["main_entity_mismatch", "location_mismatch"]` | Alasan konflik |
| `reason` | `Topik sama, tetapi entitas dan lokasi berbeda.` | Penjelasan |

Cara membaca data:

- `AUTO_MERGE` berarti merge benar-benar dieksekusi.
- `MERGE_CANDIDATE` berarti butuh validasi LLM/operator dan belum tentu dieksekusi.
- `DO_NOT_MERGE` menjadi guard agar pair yang sama tidak auto-merge di run berikutnya.

## 7. Audit Job Issue Detection

### `issue_detection_jobs`

Fungsi:

- Mencatat setiap Celery job issue detection.
- Cocok untuk mencari penyebab gagal atau melihat hasil ringkas run.

Contoh row sukses:

| Kolom | Contoh nilai | Arti |
| --- | --- | --- |
| `job_id` | `5b9c0000-1111-4444-9999-120000000002` | ID job |
| `celery_task_id` | `celery-abc-123` | ID task Celery |
| `platform` | `instagram` | Platform |
| `step` | `run_all` | Step yang dijalankan |
| `status` | `SUCCEEDED` | Job sukses |
| `payload_json` | `{"backfill_mode": false}` | Input job |
| `result_json` | `{"generated_issues": 1, "assigned_existing": 3}` | Hasil ringkas |
| `retry_count` | `0` | Jumlah retry |
| `input_token_count` | `1200` | Token input LLM |
| `output_token_count` | `320` | Token output LLM |

Contoh row sukses dengan cluster ditolak:

```json
{
  "generated_issues": 1,
  "rejected_clusters": [
    {
      "cluster_id": "issue-assignment-v1:LAW_CRIME:CORRUPTION_CASE:cluster-8",
      "members": 4,
      "reason": "Campuran tiga insiden berbeda dalam satu cluster."
    }
  ]
}
```

Cara membaca data:

- `FAILED` berarti error teknis job.
- Cluster yang ditolak LLM bisa tetap muncul di job `SUCCEEDED` melalui `result_json.rejected_clusters`.
- `input_token_count` dan `output_token_count` membantu memantau biaya LLM.

## 8. Contoh State Berdasarkan Tahap

### Baru selesai Job 1 discovery

```text
social_contents.detail_status  = WAITING atau PENDING
social_contents.comment_status = SKIPPED, WAITING, atau PENDING
social_content_enrichments     = belum ada row
social_content_embeddings      = belum ada row
social_content_issue_assignments = belum ada row
```

Makna:

- Content baru ditemukan.
- Detail dan komentar belum lengkap. Untuk content yang baru ditemukan tanpa `comment_count`, `comment_status` memakai `SKIPPED/comment_count_unavailable` sampai Job 2 mengisi detail.
- Belum masuk AI.

### Selesai detail dan comment crawl

```text
social_contents.detail_status = DONE
social_contents.comment_status = DONE
social_contents.caption_clean is not null
social_comments berisi komentar content
```

Makna:

- Data content siap menjadi kandidat enrichment.
- Tidak semua content otomatis relevan untuk AI.

### Selesai AI enrichment dan relevan

```text
social_content_enrichments.enrichment_status = DONE
social_content_enrichments.should_enrich = true
social_content_enrichments.primary_topic is not null
social_content_enrichments.subtopic is not null
```

Makna:

- Content masuk kandidat issue detection.
- Portal analytics dapat memakai topic/entity/location.

### Selesai embedding, belum assigned

```text
social_content_embeddings.embedding_status = COMPLETED
social_content_issue_assignments.assignment_status = PENDING
social_content_issue_assignments.issue_id is null
```

Makna:

- Content sudah siap ikut clustering normal atau micro/provisional group.
- Pada flow normal terbaru, content tidak langsung masuk nearest issue existing hanya karena similarity tinggi.

### Sudah menjadi member issue

```text
social_content_issue_assignments.assignment_status = ASSIGNED
social_content_issue_assignments.issue_id = social_issues.id
social_issues.status = ACTIVE
```

Makna:

- Content sudah resmi masuk issue.
- Untuk melihat detail issue, join ke `social_issues`.

### Selesai comment enrichment

```text
social_comment_enrichments.sentiment_status = DONE
social_comment_enrichments.emotion_status = DONE
social_comment_enrichments.embedding_status = DONE
social_comment_enrichments.enrichment_version = comment-enrichment-v2
```

Makna:

- Komentar sudah punya sentiment, emotion, dan embedding.
- Comment enrichment tidak mengubah status issue detection content.

## 9. Query Praktis

### Melihat content dan enrichment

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
    e.main_event,
    e.location,
    e.event_date
from social_contents c
left join social_content_enrichments e
    on e.social_content_id = c.id
where c.platform = 'instagram'
order by c.published_at desc nulls last, c.id desc
limit 50;
```

### Melihat hasil comment enrichment

```sql
select
    c.id as comment_id,
    c.content_id,
    c.username,
    c.comment_text,
    e.sentiment,
    e.sentiment_score,
    e.sentiment_status,
    e.emotion,
    e.emotion_score,
    e.emotion_status,
    e.embedding_model,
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
limit 50;
```

### Kolom comment di Content Management

Admin web dashboard `Content Management` menampilkan dua kolom observability comment:

```text
Comment Crawl = comment_crawl_enabled + comment_status + comments_crawl_mode/min_count
Comment AI    = comment_enrichment_status + analyzed_comment_count/stored_comment_count
```

Nilai `Comment Crawl` ditentukan per content dari konfigurasi target account dan metadata content saat ini:

```sql
comment_crawl_enabled =
    target account ditemukan
    and social_target_accounts.comments_enabled = true
    and social_contents.comment_count > 0
    and (
        social_target_accounts.comments_crawl_mode <> 'MIN_COMMENT_COUNT'
        or social_contents.comment_count >= coalesce(social_target_accounts.comments_min_count, 500)
    )
```

Makna label UI:

| Bagian UI | Sumber data | Makna |
| --- | --- | --- |
| `ON` / `OFF` | `comment_crawl_enabled` hasil kalkulasi backend | Apakah content ini eligible untuk comment crawl berdasarkan rule target account dan jumlah komentar. |
| `WAITING`, `PENDING`, `PARTIAL`, `DONE`, `FAILED`, `SKIPPED` | `social_contents.comment_status` | Status operasional crawl comment untuk content tersebut. `SKIPPED` berarti belum eligible saat ini, tetapi masih bisa dievaluasi ulang oleh Job 3. |
| `ALL` | `social_target_accounts.comments_crawl_mode` | Target account diset untuk crawl comment semua content yang punya `comment_count > 0`. |
| `Min 500` | `comments_crawl_mode = MIN_COMMENT_COUNT` dan `comments_min_count` | Content hanya eligible jika `comment_count >= comments_min_count`; default threshold `500`. |

Catatan penting: `OFF` di dashboard bukan berarti Job 3 global sedang nonaktif. `OFF` berarti content tersebut tidak eligible menurut rule per target/content saat dashboard dibuka. Status global pipeline tidak disimpan sebagai flag per content.

Untuk content yang tidak eligible, database memakai `comment_status = 'SKIPPED'` agar tidak terlihat seolah-olah sedang menunggu crawl. Reason yang umum:

| `comment_status_reason` | Kondisi |
| --- | --- |
| `comment_count_unavailable` | Content baru ditemukan atau detail belum menyediakan jumlah komentar. |
| `comment_crawl_disabled` | Comment crawl di target account sedang nonaktif. |
| `below_min_comment_count` | Mode `MIN_COMMENT_COUNT`, tetapi `comment_count` masih di bawah threshold. |
| `target_account_missing` | Row content tidak punya target account yang valid. |

`SKIPPED` bukan status final permanen. Job 3 tetap memasukkan `SKIPPED` ke kandidat evaluasi, lalu filter rule menentukan apakah row sudah boleh dicrawl. Saat target comment crawl dinyalakan, threshold diturunkan, atau detail crawl berikutnya menaikkan `comment_count` sampai memenuhi minimum, row dapat berubah lagi menjadi `WAITING` dan diproses.

Nilai `Comment AI` dihitung dari komentar yang benar-benar tersimpan di `social_comments` dan hasil Job 6 di `social_comment_enrichments`:

```sql
stored_comment_count =
    count(social_comments.id)
    where comment_text is not null
      and btrim(comment_text) <> ''

analyzed_comment_count =
    count(social_comments.id)
    where sentiment_status = 'DONE'
       or emotion_status = 'DONE'
```

Mapping `comment_enrichment_status`:

| Status UI | Kondisi |
| --- | --- |
| `DISABLED` | `stored_comment_count = 0` dan `comment_crawl_enabled = false`. |
| `NOT_CRAWLED` | `stored_comment_count = 0` dan `comment_crawl_enabled = true`. |
| `PENDING` | Ada komentar tersimpan, tetapi belum ada yang selesai dianalisis Job 6. |
| `PARTIAL` | Sebagian komentar tersimpan sudah selesai dianalisis Job 6. |
| `DONE` | Semua komentar tersimpan sudah selesai dianalisis Job 6. |

Contoh tampilan:

```text
Comment Crawl: OFF SKIPPED ALL
Comment AI:    DISABLED 0 / 0
```

Artinya: content tidak eligible untuk crawl comment menurut rule saat ini, status crawl comment di row content adalah `SKIPPED`, mode target account adalah `ALL`, dan belum ada komentar non-empty yang tersimpan ataupun dianalisis.

### Melihat content yang sudah jadi issue

```sql
select
    c.id as content_id,
    c.content_url,
    c.published_at,
    e.primary_topic,
    e.subtopic,
    si.id as issue_id,
    si.name as issue_name,
    si.status as issue_status,
    ass.similarity,
    ass.relation_type
from social_content_issue_assignments ass
join social_contents c
    on c.id = ass.social_content_id
left join social_content_enrichments e
    on e.social_content_id = c.id
join social_issues si
    on si.id = ass.issue_id
where ass.assignment_version = 'issue-assignment-v1'
  and ass.assignment_status = 'ASSIGNED'
order by si.last_seen_at desc, c.published_at desc nulls last;
```

### Melihat ranking issue precomputed

```sql
select
    si.id,
    si.name,
    si.status,
    si.last_seen_at,
    m.growth_level,
    m.current_window_count,
    m.previous_window_count,
    m.absolute_growth,
    m.growth_rate,
    m.priority_score,
    m.calculated_at as metrics_calculated_at
from social_issues si
left join social_issue_metrics m
    on m.issue_id = si.id
   and m.platform = 'instagram'
where si.status in ('ACTIVE', 'COOLING_DOWN', 'CLOSED')
order by
    case si.status
        when 'ACTIVE' then 0
        when 'COOLING_DOWN' then 1
        when 'CLOSED' then 2
        else 3
    end,
    case m.growth_level
        when 'RAPID' then 0
        when 'RISING' then 1
        when 'STABLE' then 2
        when 'DECLINING' then 3
        else 4
    end,
    m.priority_score desc nulls last,
    si.last_seen_at desc nulls last
limit 50;
```

### Melihat kandidat issue detection yang belum assigned

```sql
select
    c.id,
    c.content_url,
    e.primary_topic,
    e.subtopic,
    emb.embedding_status,
    ass.assignment_status
from social_contents c
join social_content_enrichments e
    on e.social_content_id = c.id
left join social_content_embeddings emb
    on emb.social_content_id = c.id
left join social_content_issue_assignments ass
    on ass.social_content_id = c.id
where e.enrichment_status = 'DONE'
  and e.should_enrich = true
  and coalesce(ass.assignment_status, 'PENDING') <> 'ASSIGNED'
order by c.published_at desc nulls last, c.id desc;
```

### Melihat cluster preview dan membernya

```sql
select
    run.id as run_id,
    snap.id as snapshot_id,
    snap.cluster_id,
    snap.status,
    snap.rejection_reason,
    member.social_content_id,
    member.caption_clean
from social_issue_cluster_runs run
join social_issue_cluster_snapshots snap
    on snap.cluster_run_id = run.id
join social_issue_cluster_snapshot_members member
    on member.cluster_snapshot_id = snap.id
where run.platform = 'instagram'
order by run.created_at desc, snap.id, member.social_content_id;
```

## 10. Pola Troubleshooting Data

Content tidak muncul di analytics:

- Cek `social_contents.published_at` tidak null.
- Cek `social_content_enrichments.enrichment_status = DONE`.
- Cek `social_content_enrichments.should_enrich = true`.
- Cek filter portal tidak mengecualikan `platform`, `topic`, `entity`, atau `location`.

Content tidak masuk issue detection:

- Cek `caption_clean` ada dan tidak kosong.
- Cek enrichment `DONE` dan `should_enrich = true`.
- Cek `primary_topic` dan `subtopic` terisi.
- Cek embedding sudah `COMPLETED`.
- Cek assignment masih `PENDING` atau sudah `LOW_CONFIDENCE`.

Issue terlihat duplikat:

- Cek `social_issue_merge_history` untuk pair issue tersebut.
- Cek apakah pernah ada `DO_NOT_MERGE`.
- Cek `main_entity`, `location`, `event_date`, dan `canonical_event_summary` di `social_issues`.

Jumlah komentar berbeda dengan platform:

- `social_contents.comment_count` adalah angka dari metadata platform.
- `social_contents.comments_collected_count` adalah komentar yang benar-benar tersimpan.
- Selisih bisa terjadi karena limit crawl, komentar private/deleted, retry berhenti, `comments_crawl_mode`, atau row hasil worker dengan `comment_text` kosong yang diskip Job 3.

Comment enrichment tidak memproses komentar:

- Cek `social_comments.comment_text` tidak `null` dan bukan whitespace.
- Cek status di `social_comment_enrichments`: `sentiment_status`, `emotion_status`, dan `embedding_status`.
- Cek `comment_enrichment_jobs.status`, `current_step`, `error_message`, dan `result_json`.
- Cek konfigurasi provider/model di env, terutama path ONNX lokal dan tokenizer lokal.
