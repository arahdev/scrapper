# Issue Detection

Dokumen ini menjelaskan feature `issue_detection` yang berjalan di `apps/api` dan ditampilkan di halaman `Issue Detection` pada dashboard web.

## Tujuan

Feature ini mengelompokkan `social_contents` yang sudah lolos `content_enrichment` menjadi issue operasional yang bisa dipantau, tanpa membuat microservice baru.

Issue detection punya dua mode operasional:

- mode manual dari halaman `Issue Detection`, yang bisa berhenti di Cluster Preview untuk review operator
- mode otomatis sebagai `Job 5` pipeline, yang menjalankan `run_issue_detection_pipeline` end to end setelah `Job 4` content enrichment sukses

Setelah `Job 5` sukses, pipeline juga membuat `Job 7` bernama `issue_metrics_refresh`. Job ini menghitung ulang growth, momentum, dan priority score issue ke tabel precomputed sehingga halaman public dan admin tidak perlu menghitung ranking berat saat dibuka.

Tujuan utamanya:

- menjadikan cluster sebagai boundary utama sebelum content masuk issue
- memakai issue existing hanya jika cluster/micro-cluster lolos validasi SAME EVENT
- membuat issue baru untuk content yang merepresentasikan event, kasus berjalan, seri event, atau isu umum yang punya anchor yang sama
- menjaga assignment tetap selektif, bukan assign borongan seluruh cluster
- mencegah false merge saat narasi mirip tetapi lokasinya, entitasnya, atau kejadiannya berbeda

Invariant normal flow:

```text
content -> grouping/cluster -> SAME EVENT validation -> issue
```

Normal Job 5 tidak lagi memakai jalur:

```text
content -> semantic nearest existing issue
```

`assign_existing_issues` masih ada untuk maintenance/manual/backfill terkontrol, tetapi bukan default path `run_issue_detection_pipeline`.

## Kandidat Masuk

Content hanya ikut pipeline issue detection jika:

- `should_enrich = true`
- `primary_topic` dan `subtopic` tidak null
- enrichment terakhir berstatus `DONE`
- `caption_clean` tersedia dan tidak kosong untuk pembuatan embedding

Setelah enrichment selesai, backend menyiapkan:

- `embedding_status = PENDING` di `social_content_embeddings`
- `assignment_status = PENDING` di `social_content_issue_assignments`

## Tabel Yang Dipakai

### `social_content_embeddings`

Menyimpan embedding per content:

- `social_content_id`
- `embedding_model`
- `embedding_version`
- `embedding_status`
- `embedding`

### `social_content_issue_assignments`

Menyimpan status assignment issue per content dan per `assignment_version`.

Field penting:

- `social_content_id`
- `assignment_version`
- `assignment_status`
- `issue_id`
- `similarity`
- `similarity_source`
- `event_consistency_status`
- `event_consistency_reasons`
- `relation_type`
- `shared_case_anchors`
- `assignment_reason`
- `cluster_id`
- `cluster_probability`
- `cluster_outlier_score`
- `cluster_retry_count`

Catatan:

- uniqueness ada di `(social_content_id, assignment_version)`
- jadi satu content hanya punya satu row assignment aktif per versi assignment
- `LOW_CONFIDENCE` masih bisa ikut clustering ulang selama `cluster_retry_count < ISSUE_DETECTION_LOW_CONFIDENCE_CLUSTER_RETRY_LIMIT`
- normal assignment tidak silently overwrite content yang sudah `ASSIGNED` ke issue berbeda; reassignment eksplisit hanya boleh lewat `force_reprocess`

### `social_issues`

Menyimpan issue yang sudah terbentuk:

- `name`
- `issue_scope`
- `primary_topic`
- `subtopic`
- `centroid_embedding`
- `canonical_embedding`
- `event_type`
- `main_entity`
- `related_entities`
- `location`
- `primary_location`
- `locations`
- `event_date`
- `event_start_date`
- `event_end_date`
- `canonical_event_summary`
- `status`
- `merged_into_issue_id`
- `first_seen_at`
- `last_seen_at`
- `content_count`
- `member_count`
- `prompt_version`

Status issue:

- `ACTIVE`
- `COOLING_DOWN`
- `CLOSED`
- `MERGED`
- `SPLIT`
- `DELETED`

Arti dan asal status:

- `ACTIVE`: status default saat issue baru dibuat dari cluster atau saat issue survivor tetap dipakai setelah merge. Issue dengan status ini masih bisa menerima assignment content baru, ikut kandidat merge issue existing, dan metadata-nya bisa di-refresh dari content yang `ASSIGNED`.
- `COOLING_DOWN`: diubah oleh job `update_issue_lifecycle` ketika issue `ACTIVE` tidak menerima update baru setelah `ISSUE_DETECTION_COOLING_DOWN_AFTER_HOURS`, tetapi belum melewati `ISSUE_DETECTION_CLOSE_AFTER_HOURS`. Status ini menandai issue yang mulai stale namun masih berada di masa tunggu sebelum ditutup. Issue ini tetap bisa menjadi kandidat assignment/merge seperti `ACTIVE`.
- `CLOSED`: diubah oleh job `update_issue_lifecycle` ketika issue `ACTIVE` atau `COOLING_DOWN` memiliki `last_seen_at` lebih lama dari `ISSUE_DETECTION_CLOSE_AFTER_HOURS`. Status ini tidak ikut kandidat assignment/merge normal, tetapi issue `CLOSED` yang masih berada dalam `ISSUE_DETECTION_REOPEN_WINDOW_DAYS` bisa diperiksa sebagai kandidat reopen dengan validasi lebih ketat.
- `MERGED`: diubah oleh flow merge issue saat sebuah issue source digabung ke issue survivor. Source tidak dihapus; `merged_into_issue_id` menunjuk ke survivor dan assignment content source dipindahkan ke survivor.
- `SPLIT`: nilai status yang masih diperbolehkan oleh constraint schema untuk kompatibilitas/histori. Flow refinement/split cluster saat ini tidak mengubah row `social_issues` menjadi `SPLIT`; hasil split dibuat sebagai cluster preview atau issue baru, sedangkan member yang keluar dari refined group tetap `PENDING`.
- `DELETED`: diubah oleh endpoint delete issue ketika user menghapus issue. Row issue tetap disimpan untuk audit, status menjadi `DELETED`, `content_count` dan `member_count` direset ke `0`, dan content yang sebelumnya `ASSIGNED` ke issue tersebut dilepas kembali menjadi assignment `PENDING`.

Transisi utama:

```text
cluster/LLM issue creation
        -> ACTIVE

ACTIVE + last_seen_at melewati cooling threshold
        -> COOLING_DOWN

ACTIVE/COOLING_DOWN + last_seen_at melewati close threshold
        -> CLOSED

AUTO_MERGE atau LLM validated merge
        -> survivor tetap ACTIVE
        -> source menjadi MERGED

delete issue endpoint
        -> DELETED
```

Catatan operasional:

- perubahan `ACTIVE -> COOLING_DOWN -> CLOSED` hanya terjadi saat job `update_issue_lifecycle` berjalan
- kandidat assignment existing issue dan merge issue existing hanya memakai issue `ACTIVE`
- `MERGED` dan `DELETED` adalah soft-state untuk audit; row issue tidak dihapus fisik

Catatan merge:

- issue yang digabung tidak dihapus
- satu row menjadi survivor dan tetap `ACTIVE`
- row source berubah menjadi `MERGED`
- `merged_into_issue_id` pada source menunjuk ke survivor
- assignment content dari source dipindah ke survivor

### `social_issue_metrics`

Menyimpan metrik ranking issue yang dihitung oleh `Job 7`:

- `issue_id`
- `platform`
- `current_window_count`
- `previous_window_count`
- `absolute_growth`
- `growth_rate`
- `growth_level`
- `growth_score`
- `volume_score`
- `engagement_score`
- `recency_score`
- `current_window_engagement`
- `priority_score`
- `calculated_at`

Tabel ini menjadi source of truth untuk sorting issue di API list. Perhitungan metric memakai content yang sudah `ASSIGNED` ke issue, timestamp utama `social_contents.published_at`, dan fallback eksplisit ke `social_contents.created_at` jika `published_at` kosong.

`growth_level` yang dipakai UI:

- `RAPID`
- `RISING`
- `STABLE`
- `DECLINING`

Catatan operasional:

- refresh dilakukan oleh `issue_metrics_refresh`, bukan saat user membuka halaman issue
- window default adalah `ISSUE_GROWTH_WINDOW_HOURS=6`
- previous window memakai durasi yang sama tepat sebelum current window
- `growth_rate` memakai baseline floor agar issue kecil tidak melonjak ekstrem karena pembagi terlalu kecil
- jika metric belum tersedia, list issue tetap dapat menampilkan issue dari `social_issues`, tetapi ranking terbaik baru akurat setelah Job 7 sukses

### `social_issue_cluster_runs`

Menyimpan satu run cluster preview:

- `id`
- `platform`
- `embedding_model`
- `embedding_version`
- `assignment_version`
- `backfill_mode`
- `range_start`
- `range_end`
- `status`
- `cluster_count`
- `content_count`
- `source_job_id`
- `payload_json`

`COMMITTED` berarti run preview sudah tidak punya cluster `PREVIEW` yang masih bisa digenerate secara normal. Generate per cluster tetap boleh memproses snapshot yang masih `PREVIEW`, sehingga generate satu cluster tidak mengunci cluster lain dalam run yang sama.

### `social_issue_cluster_snapshots`

Menyimpan snapshot cluster yang tampil di tab Cluster Preview:

- `cluster_run_id`
- `cluster_id`
- `primary_topic`
- `subtopic`
- `status`
- `generated_issue_id`
- `rejection_reason`
- metrik kualitas cluster seperti `mean_pairwise_similarity`, `p10_pairwise_similarity`, `cluster_diameter`

Status snapshot:

- `PREVIEW`
- `GENERATED`
- `REJECTED`
- `FAILED`
- status diagnostik reuse seperti `ALREADY_PREVIEWED`, `PREVIOUSLY_REJECTED`, `ALREADY_PROCESSED`

Jika LLM menolak cluster dengan `is_valid_issue=false`, reason LLM disimpan ke `rejection_reason` dan ikut muncul di API preview/detail.

### `social_issue_cluster_snapshot_members`

Menyimpan member dari tiap snapshot cluster:

- `cluster_snapshot_id`
- `social_content_id`
- `embedding`
- `caption_clean`
- `author_username`
- `published_at`
- `primary_topic`
- `subtopic`
- `cluster_probability`
- `cluster_outlier_score`

### `social_issue_merge_history`

Menyimpan audit merge:

- `survivor_issue_id`
- `source_issue_id`
- `decision`
- `merge_score`
- `shared_case_anchors`
- `conflict_reasons`
- `reason`

`decision` dapat berisi:

- `AUTO_MERGE`: pair lolos gate metadata dan langsung digabung
- `MERGE_CANDIDATE`: pair ambigu dan butuh validasi LLM; status ini sendiri tidak mengeksekusi merge
- `DO_NOT_MERGE`: pair dinilai beda kasus dan menjadi guard agar pair yang sama tidak auto-merge pada run berikutnya

Pair history diperlakukan unordered. Jika `(A, B)` pernah dicatat `DO_NOT_MERGE`, maka `(B, A)` juga dianggap sudah ditolak.

`social_issue_merge_history` hanya untuk operasi issue-to-issue merge. Reuse cluster ke issue existing tidak dicatat sebagai merge.

### `social_issue_cluster_assignment_history`

Menyimpan audit keputusan cluster atau micro-cluster terhadap issue:

- `cluster_run_id`
- `cluster_id`
- `cluster_source`: `CLUSTER` atau `MICRO_CLUSTER`
- `candidate_issue_id`
- `final_issue_id`
- `decision`: `REUSE_EXISTING`, `CREATE_NEW`, `REJECTED`, atau `LOW_CONFIDENCE`
- `similarity`, `canonical_similarity`, `centroid_similarity`
- `event_consistency_status`
- `event_consistency_reasons`
- `shared_case_anchors`
- `assignment_version`
- `created_at`

Tabel ini memisahkan audit reuse cluster dari audit merge issue. Jika cluster reuse Issue A karena SAME EVENT, catatannya masuk tabel ini. Jika Issue A dan Issue B digabung, catatannya tetap masuk `social_issue_merge_history`.

### `issue_detection_jobs`

Menyimpan status Celery job issue detection.

Untuk job yang sukses, `result_json` berisi ringkasan step. Jika cluster ditolak LLM, `result_json.rejected_clusters` berisi:

```json
[
  {
    "cluster_id": "issue-assignment-v1:LAW_CRIME:VIOLENT_CRIME:401:1747b2e96fd7",
    "members": 4,
    "reason": "Campuran tiga insiden berbeda..."
  }
]
```

`error_message` hanya terisi jika job gagal exception. Penolakan cluster oleh LLM bukan job error, jadi ditampilkan sebagai rejected cluster, bukan error.

### `pipeline_runs` untuk Job 5 dan Job 7

Saat berjalan otomatis dari pipeline, backend juga membuat satu row global:

```text
job_type = issue_detection
target_account_id = null
target_account = Global Issue Detection
cycle_id = cycle yang sama dengan Job 4
status = queued/running/succeeded/failed
```

Row ini hanya wrapper operational agar tampil di `Running Jobs`. Audit detail tetap disimpan di `issue_detection_jobs`.

Setelah row Job 5 berstatus `succeeded`, backend membuat row tambahan:

```text
job_type = issue_metrics_refresh
target_account_id = null
target_account = Issue Metrics Refresh
cycle_id = cycle yang sama dengan Job 5
status = queued/running/succeeded/failed
```

Job 7 tidak menunggu Job 6 comment enrichment, dan Job 6 tidak menunggu Job 7. Keduanya dipicu terpisah setelah Job 5 sukses. Jika Job 7 gagal dispatch atau gagal running, Job 5 tetap dianggap sukses; kegagalan metric dicatat di row Job 7.

### Parameter otomatis Job 5

Job 5 memakai `IssueDetectionRunRequest` yang sama dengan tombol manual, tetapi nilainya diambil dari environment pipeline:

```env
PIPELINE_ISSUE_DETECTION_ENABLED=true
PIPELINE_ISSUE_DETECTION_BATCH_SIZE=100
PIPELINE_ISSUE_DETECTION_FORCE_REPROCESS=false
PIPELINE_ISSUE_DETECTION_BACKFILL_MODE=false
```

Default produksi yang disarankan adalah:

- `PIPELINE_ISSUE_DETECTION_ENABLED=true`
- `PIPELINE_ISSUE_DETECTION_FORCE_REPROCESS=false`
- `PIPELINE_ISSUE_DETECTION_BACKFILL_MODE=false`

Dengan default itu, Job 5 berjalan rutin setelah Job 4 sukses dan hanya memproses kandidat pending/stale yang normal. Mode ini memakai window clustering rutin dari `ISSUE_DETECTION_CLUSTER_WINDOW_DAYS` dan `ISSUE_DETECTION_CLUSTER_STEP_DAYS`.

Jika `PIPELINE_ISSUE_DETECTION_BACKFILL_MODE=true`, Job 5 memakai cakupan histori dari `ISSUE_DETECTION_BACKFILL_DAYS`. Mode ini cocok untuk bootstrap data lama atau reprocessing historis terkontrol, bukan untuk run harian.

Window Job 5 selalu anchored ke waktu job berjalan, bukan ke tanggal data terakhir di database:

```text
normal mode:
now() - ISSUE_DETECTION_CLUSTER_WINDOW_DAYS sampai now()

backfill mode:
now() - ISSUE_DETECTION_BACKFILL_DAYS sampai now()
```

Kandidat content difilter memakai `coalesce(published_at, created_at)`. Jika data terakhir lebih tua dari window normal, Job 5 bisa selesai dengan kandidat `0` walaupun masih ada data lama di database. Untuk memproses data lama, gunakan backfill mode atau perbesar window secara eksplisit.

Jika `PIPELINE_ISSUE_DETECTION_FORCE_REPROCESS=true`, issue detection boleh mengambil ulang kandidat yang sudah punya state sebelumnya sesuai logic service issue detection. Gunakan ini hanya untuk maintenance atau setelah perubahan besar pada versi embedding/assignment/prompt, karena bisa membuat run lebih berat dan mengubah assignment yang sebelumnya sudah diproses.

## Embedding

Embedding dibuat dengan:

- model `intfloat/multilingual-e5-small`
- `sentence-transformers`
- CPU only
- batch internal model tetap `8`

Index similarity memakai:

- `faiss-cpu`
- `IndexFlatIP`
- path default `storage/faiss`

PostgreSQL tetap menjadi source of truth. FAISS hanya cache/index runtime untuk similarity search.

## Input dan Output Per Tahap

Bagian ini menjelaskan kontrak logis per step, bukan hanya nama task.

### Input awal dari `content_enrichment`

Issue detection membaca hasil enrichment terakhir per content:

- `should_enrich`
- `primary_topic`
- `subtopic`
- `enrichment_status`

Content hanya eligible jika enrichment terakhir:

- `DONE`
- `should_enrich = true`
- `primary_topic is not null`
- `subtopic is not null`
- `caption_clean is not null`

### Output step `generate_pending_embeddings`

Input:

- content eligible yang belum punya embedding selesai

Output:

- row `COMPLETED` di `social_content_embeddings`
- row `PENDING` di `social_content_issue_assignments`
- embedding normalized untuk tiap content

### Output step `cluster_pending_contents`

Input:

- content dengan embedding `COMPLETED`
- assignment `PENDING`, atau `LOW_CONFIDENCE` yang retry count-nya belum mencapai limit
- `issue_id is null`

Output:

- `cluster_id`
- `cluster_probability`
- `cluster_outlier_score`

Belum ada `issue_id` di tahap ini. Clustering hanya membentuk kandidat cluster.

### Output step `generate_issues`

Input:

- cluster valid hasil tahap sebelumnya
- micro/provisional group berisi 1-2 content pending jika tidak masuk cluster normal
- representative captions dinamis
- profil ringkas seluruh cluster
- output JSON dari LLM

Output:

- bisa membuat row baru di `social_issues`
- bisa reuse issue existing hanya jika SAME EVENT validation lolos di level cluster
- tiap member cluster bisa berakhir sebagai:
  - `ASSIGNED`
  - `LOW_CONFIDENCE`
  - tetap `PENDING`
- cluster yang ditolak LLM masuk `rejected_clusters` di job result
- jika berasal dari preview, `social_issue_cluster_snapshots.rejection_reason` terisi
- micro/provisional group tidak membuat issue baru dari singleton; jika tidak cukup kuat untuk reuse issue existing, content tetap `LOW_CONFIDENCE` atau `PENDING`

### Output step `issue_metrics_refresh`

Input:

- issue dari `social_issues`
- assignment `ASSIGNED` di `social_content_issue_assignments`
- content terkait di `social_contents`
- window `ISSUE_GROWTH_WINDOW_HOURS`

Output:

- upsert row `social_issue_metrics` per `(issue_id, platform)`
- `metrics_calculated_at` pada response issue list/detail
- progress Job 7 di `pipeline_runs.result_json`

Step ini memakai Redis lock per platform. Jika refresh lain masih berjalan, request berikutnya diskip tanpa membuat proses utama gagal.

Sort mode issue list membaca metric precomputed:

- `recommended`: status issue, growth level, `priority_score`, lalu `last_seen_at`
- `fastest_growth`: `growth_score`, `growth_rate`, lalu `current_window_count`
- `most_discussed`: `current_window_count`, lalu `priority_score`
- `most_engaged`: `engagement_score`, lalu `current_window_engagement`
- `newest`: `last_seen_at`

## Representasi Vektor dan Similarity

### Embedding content

Setiap `caption_clean` tidak langsung di-encode mentah. Backend lebih dulu membentuk `event_embedding_text`, yaitu caption yang:

- tetap mempertahankan fakta event utama
- menghapus boilerplate seperti warning, ajakan follow/like/share, disclaimer, hashtag/mention yang tidak informatif
- tidak mengubah `caption_clean` asli di database

Input ke model E5 memakai format:

```text
passage: <event_embedding_text>
```

Setelah itu teks di-encode menggunakan:

- `intfloat/multilingual-e5-small`
- `sentence-transformers`
- `normalize_embeddings=True`

Karena embedding sudah dinormalisasi, panjang vektor mendekati `1.0`.

### Rumus similarity

Similarity yang dipakai adalah cosine similarity. Karena embedding sudah normalized, cosine similarity sama dengan dot product:

```text
cosine_similarity(a, b) = sum(a_i * b_i)
```

Di implementasi saat ini, helper `_cosine()` cukup menjumlahkan hasil perkalian elemen per elemen dari dua vektor normalized.

### Field `similarity` di database

Field `social_content_issue_assignments.similarity` bisa diisi dari beberapa jalur:

1. `generate_issues` membuat issue baru
   - `similarity = cosine(content_embedding, issue_representation_embedding baru)`
2. `generate_issues` reuse issue existing setelah SAME EVENT validation
   - `similarity = cosine(content_embedding, canonical_embedding atau centroid_embedding issue target)`
3. `assign_existing_issues` manual/maintenance
   - `similarity = cosine(content_embedding, issue_centroid_embedding lama)`

Artinya `similarity` tidak selalu berarti kemiripan terhadap cluster centroid. Nilai itu selalu merepresentasikan kemiripan terhadap issue target pada jalur assignment yang dipakai.

Field `similarity_source` menjelaskan asal skor:

- `EXISTING_ISSUE_CENTROID`
- `NEW_ISSUE_CANONICAL_REPRESENTATION`
- `CLUSTER_CENTROID`

## Cara Kerja `assign_existing_issues`

Step ini masih tersedia untuk maintenance/manual/backfill terkontrol, tetapi tidak dipanggil oleh normal `run_issue_detection_pipeline`.

Pada flow normal, reuse issue existing dilakukan di level cluster/micro-cluster setelah LLM menghasilkan metadata cluster dan SAME EVENT gate mengecek kompatibilitas event. Dengan begitu, similarity hanya dipakai sebagai sinyal kandidat, bukan bukti final bahwa content boleh masuk issue existing.

Filter issue existing:

- `status in ('ACTIVE', 'COOLING_DOWN')`
- `primary_topic` sama
- `last_seen_at` masih di dalam `ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS`
- `centroid_embedding is not null`

Algoritme:

1. ambil seluruh centroid issue existing untuk topic terkait
2. bangun `faiss.IndexFlatIP`
3. score kandidat terhadap `canonical_embedding` dan `centroid_embedding`
4. untuk tiap kandidat, jalankan event consistency guard berbasis fakta ringan dari caption dan metadata issue
5. kandidat `INCONSISTENT` diturunkan skornya agar tidak auto-assign
6. jika skor melewati `ISSUE_DETECTION_EXISTING_ISSUE_THRESHOLD`, content langsung `ASSIGNED`
7. update dengan relation `RELATED_UPDATE` juga bisa assigned jika similarity melewati `ISSUE_DETECTION_ASSIGNMENT_THRESHOLD` dan punya shared case anchor

Karena step ini bypass boundary cluster, jangan jadikan step ini default Job 5 normal.

Event consistency guard memeriksa beberapa sinyal ringan:

- lokasi
- entitas utama
- tanggal event
- overlap token event penting

Status yang bisa dihasilkan:

- `CONSISTENT`
- `PARTIAL`
- `UNKNOWN`
- `INCONSISTENT`

Setelah assignment, metadata issue lama di-refresh dari seluruh content `ASSIGNED`, termasuk:

- `content_count`
- `member_count`
- `main_entity`
- `related_entities`
- `primary_location`
- `locations`
- `event_start_date`
- `event_end_date`
- `centroid_embedding`
- `canonical_embedding`

Content `LOW_CONFIDENCE`, `PENDING`, atau `INCONSISTENT` tidak ikut menghitung ulang metadata issue.

## Clustering: Window, HDBSCAN, dan Validasi Cluster

### Pemecahan window

Clustering tidak lagi membaca seluruh histori sekaligus.

Parameter:

- `ISSUE_DETECTION_BACKFILL_DAYS`
- `ISSUE_DETECTION_CLUSTER_WINDOW_DAYS`
- `ISSUE_DETECTION_CLUSTER_STEP_DAYS`

Konsep:

- `BACKFILL_DAYS` menentukan seberapa jauh histori dibaca
- `CLUSTER_WINDOW_DAYS` menentukan ukuran potongan waktu cluster
- `CLUSTER_STEP_DAYS` menentukan seberapa jauh window berikutnya digeser

Dengan begitu, window bisa overlap. Tujuannya agar event yang muncul di tepi window tetap punya peluang masuk cluster yang relevan, tetapi tidak perlu meng-cluster semua 365 hari sekaligus.

### Grouping sebelum HDBSCAN

Kandidat dikelompokkan per:

- `primary_topic`
- `subtopic`
- `time window`

Jadi content beda subtopic atau beda window tidak masuk proses cluster yang sama, walaupun masih satu `primary_topic`.

### HDBSCAN dan validasi cluster

Cluster awal dibentuk dengan HDBSCAN pada embedding yang sudah dinormalisasi.

Parameter utama:

- `ISSUE_DETECTION_CLUSTER_MIN_CONTENTS`
- `ISSUE_DETECTION_HDBSCAN_MIN_SAMPLES`
- `ISSUE_DETECTION_MEMBERSHIP_PROBABILITY_THRESHOLD`

Member dengan `probabilities_` rendah dikeluarkan lebih dulu sebelum cluster dianggap valid.

### Metrik kualitas cluster

Cluster tidak cukup hanya “punya label HDBSCAN”. Cluster masih harus lolos beberapa guard:

- `mean_pairwise_similarity >= ISSUE_DETECTION_CLUSTER_COHESION_THRESHOLD`
- `p10_pairwise_similarity >= ISSUE_DETECTION_CLUSTER_P10_SIMILARITY_THRESHOLD`
- dominant subtopic ratio memenuhi threshold
- duplicate dominance tidak berlebihan

Diagnostik yang dicatat/log:

- `mean_pairwise_similarity`
- `min_pairwise_similarity`
- `p10_pairwise_similarity`
- `cluster_diameter`
- `detected_subcluster_count`
- `representative_content_ids`

`cluster_diameter` saat ini dihitung sebagai:

```text
cluster_diameter = 1 - min_pairwise_similarity
```

Semakin kecil diameter, semakin rapat cluster-nya.

### Secondary subcluster validation

Setelah HDBSCAN memberi cluster awal, backend masih menjalankan validasi kedua memakai `AgglomerativeClustering` dengan:

- cosine distance precomputed
- average linkage
- `ISSUE_DETECTION_SUBCLUSTER_DISTANCE_THRESHOLD`
- `ISSUE_DETECTION_SUBCLUSTER_MIN_CONTENTS`

Jika satu cluster besar ternyata terbagi menjadi beberapa subcluster kuat, cluster itu dipecah dulu. Tujuannya mencegah dua kejadian berbeda yang sama-sama “mirip topik” tetap lolos sebagai satu issue.

Kalau subcluster hasil pecahan tidak memenuhi minimum member atau kualitas cluster, subcluster tersebut tidak dibuat menjadi issue dan member-nya tetap `PENDING`.

### Refinement candidate cluster

Setelah HDBSCAN dan secondary subcluster validation menghasilkan coarse cluster yang valid, backend menjalankan refinement tambahan di service layer sebelum cluster disimpan sebagai preview atau dikirim ke LLM.

Refinement ini hanya boleh:

- mempertahankan coarse cluster apa adanya
- memecah coarse cluster menjadi beberapa refined group

Refinement tidak melakukan merge antar coarse cluster berbeda.

Sinyal utama refinement berasal dari metadata enrichment:

- `main_event`
- `main_entity`
- `location`
- `event_date`

`primary_topic` dan `subtopic` tetap dipakai untuk grouping HDBSCAN, tetapi tidak dipakai sebagai bukti bahwa dua content adalah kasus yang sama. Entity juga tidak harus exact match karena satu ongoing case bisa memiliki aktor berbeda pada tiap update.

Backend membuat event representation ringkas untuk tiap member, meng-encode dengan model embedding issue detection existing, lalu membangun graph similarity antar member dalam coarse cluster yang sama. Dua member dihubungkan jika:

- similarity event representation melewati `ISSUE_REFINEMENT_SIMILARITY_HIGH` dan ada edge anchor yang cukup, atau
- similarity melewati `ISSUE_REFINEMENT_SIMILARITY_LOW` dan ada edge anchor yang cukup

Edge anchor yang cukup saat ini adalah event context spesifik atau lokasi spesifik. Entity tetap dihitung sebagai diagnostic anchor, tetapi entity saja tidak cukup untuk membuat edge karena orang/lembaga yang sama bisa muncul di beberapa isu berbeda. `event_date`, `primary_topic`, dan `subtopic` hanya supporting evidence. Field tersebut tidak cukup untuk menghubungkan dua member jika berdiri sendiri. Strong anchor dihitung dari specificity token di candidate cluster: token yang terlalu umum di cluster otomatis turun bobot, sementara acronym, token unik panjang, token dengan angka non-tahun, named-entity style token dari caption, dan token dari field structured seperti entity/lokasi lebih kuat ketika jarang muncul. Dengan pola ini istilah umum seperti kategori institusi, topik besar, atau lokasi terlalu luas tidak perlu dipelihara lewat stoplist manual.

Prinsip penting refinement:

- cosine similarity adalah sinyal semantik, bukan bukti tunggal bahwa dua content adalah issue yang sama
- high similarity tetap membutuhkan edge anchor yang cukup
- single shared token generik tidak cukup menjadi event context, misalnya sama-sama membahas `kebakaran`, `kecelakaan`, `transportasi`, `pemerintah`, atau tanggal/tahun yang sama
- tahun biasa seperti `2026` tidak dihitung sebagai identifier anchor
- identifier yang spesifik seperti acronym, nomor perkara, kode indeks, nama rute/proyek, atau named entity yang muncul di caption dapat menjadi anchor jika konsisten
- lokasi spesifik harus cukup overlap; lokasi luas seperti negara/provinsi/kota besar tidak boleh mudah menyambungkan isu yang berbeda
- entity-only tidak cukup untuk edge karena tokoh/lembaga yang sama bisa muncul pada beberapa isu berbeda di hari yang sama
- member yang keluar dari refined group tetap `PENDING`; jika subgroup hasil split berukuran di bawah `ISSUE_REFINEMENT_MIN_GROUP_SIZE`, subgroup itu tidak masuk preview/LLM

Connected components dari graph belum langsung menjadi refined groups final. Backend menjalankan component purity check:

1. hitung average event similarity tiap member terhadap member lain dalam component
2. pilih medoid, yaitu member aktual dengan average similarity tertinggi
3. evaluasi tiap member terhadap medoid
4. member dipertahankan jika similarity ke medoid melewati `ISSUE_REFINEMENT_SIMILARITY_HIGH` dengan edge anchor yang cukup, atau melewati `ISSUE_REFINEMENT_MEMBER_MIN_SIMILARITY` dengan edge anchor yang cukup
5. member yang dilepas membentuk singleton atau subgroup lain jika masih saling related

Group dengan size di bawah `ISSUE_REFINEMENT_MIN_GROUP_SIZE` tidak diteruskan ke preview/LLM; member tetap `PENDING` dan `issue_id` tetap null agar masih bisa bertemu pasangan pada crawl berikutnya.

#### Regression expectations

Contoh acuan dari audit `cluster-preview.txt`:

- Kebakaran Imogiri/Toko Dua Putra dan Citra Sudiang Makassar harus split. Hanya refined group Imogiri berukuran 3 yang boleh masuk preview; Makassar berukuran 2 tetap `PENDING`.
- Karhutla berukuran 2 dan biodiversitas Leuser berukuran 1 harus split; tidak ada group yang masuk preview karena semua di bawah minimum 3.
- Cluster MSCI August Review boleh mempertahankan berita MSCI/IHSG yang terkait review/status Emerging Markets, tetapi ETF Emas harus keluar.
- Pajak kontrakan, dividen Danantara, dan Danantara menjadi pemegang saham BEI harus pecah; tokoh yang sama atau tanggal sama tidak cukup sebagai anchor.
- Tiga berita LRT Jakarta dapat menjadi satu group; transportasi laut Kepulauan Seribu/TransJakarta harus keluar.
- Cluster transportasi campur seperti kecelakaan Ring Road Selatan, anak di KRL, bus Transjakarta mogok, phantom traffic, Jalan Solo, Jalan Bogem, dan Pasar Ngijon tidak boleh menjadi satu preview hanya karena sama-sama `TRAFFIC` atau sama-sama memakai kata `kecelakaan`.
- Raja Juli/KPK/amplop/Kuansing tetap satu kasus; Yaqut/kuota haji harus keluar.
- Sutrimo/ekshumasi dan Tio/aborsi harus split; hasil 2+1 tidak masuk preview.
- HUT RI/upacara dan Sidang Tahunan MPR/pemutaran lagu harus split; hasil 2+1 tidak masuk preview.
- Jembatan/air bersih, insentif motor listrik, Perpres ojol, dan analisis pidato harus pecah; tidak ada subgroup yang masuk preview jika tidak mencapai minimum 3.

Positive control yang harus tetap lolos:

- BNN/MR alias Bos Gendut/Kampung Bahari tetap satu ongoing case meski ada pengembangan lokasi.
- The Sounds Project/challenge Quran/miras/Newport/pencarian/penangkapan/tersangka/respons Yusril tetap satu ongoing case.
- Putusan MK Nomor 275/PUU-XXIII/2025 tentang penghinaan Presiden/Wapres tetap satu issue.
- Kaesang/Pileg 2029/Dapil Jawa Tengah V dan respons terkait tetap satu issue.
- Pengajuan/pencalonan pimpinan Bank Indonesia oleh Presiden tetap satu rangkaian issue.

## Representative Caption

LLM tidak menerima semua caption mentah dalam cluster. Untuk hemat token, backend memilih caption representatif secara dinamis:

- cluster `<= 5` member: semua caption dipakai
- cluster `6-15` member: maksimal 5 caption
- cluster `> 15` member: maksimal `ISSUE_DETECTION_REPRESENTATIVE_MAX`, default 7

Pemilihan caption tetap berbasis cluster embedding yang sudah terbentuk. Metadata event hanya menjadi sinyal tambahan untuk membuat input LLM lebih representatif.

Kriteria pemilihan:

- caption paling dekat centroid
- caption paling informatif
- caption yang mewakili entitas utama dominan
- caption yang memuat update atau perkembangan kasus
- anggota dekat batas cluster, misalnya probability lebih rendah

Guard tambahan:

- hindari caption duplikat
- usahakan sumber/author berbeda
- tiap caption maksimal `ISSUE_DETECTION_CAPTION_MAX_CHARS`, default 800 karakter
- total caption maksimal sekitar `ISSUE_DETECTION_TOTAL_CAPTION_MAX_TOKENS`, default 1200 token
- pemotongan caption dilakukan berbasis kalimat
- kalimat yang memuat `main_entity`, `location`, `event_date`, institusi, pelaku/korban, dan tindakan utama diprioritaskan

Selain caption representatif, backend juga mengirim `cluster_profile` ringkas dari seluruh anggota cluster:

- maksimal 10 `main_entities`
- maksimal 5 `locations`
- rentang `event_date`
- `topic`
- `subtopic`
- `cluster_size`

## LLM Contract

Prompt issue generation sekarang diarahkan untuk menjawab apakah caption representatif dan profil cluster membahas anchor issue/kasus yang sama. Valid issue tidak harus selalu satu event tunggal.

Scope yang valid:

- `SPECIFIC_EVENT`: satu kejadian spesifik
- `ONGOING_CASE`: satu kasus berjalan dengan update berbeda, seperti penggeledahan, bantahan, konferensi pers, penyelidikan, penetapan tersangka, evakuasi, atau perkembangan korban
- `EVENT_SERIES`: rangkaian event yang masih satu seri/operasi/kampanye/program
- `GENERAL_ISSUE`: isu umum yang jelas sama tetapi tidak terikat satu event/kasus

Schema JSON:

```json
{
  "issue_name": "",
  "issue_scope": "ONGOING_CASE",
  "is_valid_issue": true,
  "is_single_event": false,
  "event_type": "",
  "canonical_event_summary": "",
  "reason": ""
}
```

Catatan implementasi:

- jika `is_valid_issue=false`, output itu bukan error
- jika `issue_scope=SPECIFIC_EVENT`, `is_single_event` umumnya `true`
- jika `issue_scope=ONGOING_CASE`, `EVENT_SERIES`, atau `GENERAL_ISSUE`, `is_single_event` boleh `false`
- `main_entity`, `location`, dan `event_date` tidak lagi diminta sebagai output LLM issue generation; field itu diambil dari hasil content enrichment di database
- storage menerima scope baru lewat constraint `social_issues_scope_check`
- issue generation dan merge validator memakai config model khusus `ISSUE_DETECTION_LLM_MODEL`, sehingga tidak otomatis mengikuti `LLM_MODEL` global yang mungkin dipakai feature lain
- default `ISSUE_DETECTION_LLM_MODEL` saat ini `MiniMax-M2.7-highspeed`; belum ada fallback model untuk flow ini
- request issue generation memakai `response_format={"type":"json_object"}` agar provider yang mendukung mode JSON diarahkan ke output terstruktur
- prompt issue generation dan merge validator dibuat single-pass: ambil satu keputusan berdasarkan anchor, jangan self-review, jangan mengulang analisis, dan balas hanya JSON final
- reasoning internal tetap aktif secara default; `ISSUE_DETECTION_REASONING_ENABLED=false` hanya dipakai jika operator sengaja ingin mengirim provider option disable thinking
- `ISSUE_DETECTION_REASONING_ENABLED=false` dengan `ISSUE_DETECTION_REASONING_DISABLE_MODE=qwen_enable_thinking` akan mengirim `extra_body.enable_thinking=false`
- request normal issue generation dan merge validator memakai `ISSUE_DETECTION_LLM_MAX_OUTPUT_TOKENS`
- jika respons LLM terpotong atau invalid JSON tetapi masih punya content, retry memakai jalur JSON retry normal budget, bukan recovery reasoning
- jika respons LLM `finish_reason=length`, content kosong, dan hanya berisi reasoning, backend mengklasifikasikan sebagai `reasoning_budget_exhausted`, lalu melakukan satu retry khusus dengan `ISSUE_DETECTION_LLM_RECOVERY_MAX_OUTPUT_TOKENS`
- jika recovery masih menghasilkan `reasoning_budget_exhausted`, cluster tetap `FAILED` dengan diagnostic `reasoning_budget_exhausted_after_recovery`; kegagalan teknis provider tidak diubah menjadi `REJECTED`

### Rejection reason dan low-confidence retry

Jika LLM mengembalikan `is_valid_issue=false`, backend:

- tidak membuat issue baru
- mengubah member cluster menjadi `LOW_CONFIDENCE`
- menaikkan `cluster_retry_count` member sebesar 1
- jika cluster berasal dari preview, snapshot menjadi `REJECTED`
- menyimpan `reason` LLM ke `social_issue_cluster_snapshots.rejection_reason`
- menambahkan ringkasan ke `issue_detection_jobs.result_json.rejected_clusters`

Contoh reason:

```text
Campuran tiga insiden berbeda: kecelakaan di Jalan Metro Tanjung Bunga, bentrokan di Jalan Veteran Selatan, dan pencurian di Jalan Tinggi Mae.
```

Member `LOW_CONFIDENCE` masih boleh masuk clustering ulang selama:

```text
cluster_retry_count < ISSUE_DETECTION_LOW_CONFIDENCE_CLUSTER_RETRY_LIMIT
```

Default limit saat ini `3`. Setelah mencapai angka itu, content tidak lagi masuk kandidat clustering rutin kecuali `force_reprocess=true`.

## Assignment Setelah Issue Baru Dibuat

Issue baru tidak langsung diberikan ke semua member cluster.

Langkahnya:

1. backend membuat canonical issue representation text dari:
   - `issue_name`
   - `canonical_event_summary`
   - ringkasan field event (`event_type`, `main_entity`, `location`, `event_date`)
2. canonical representation ini di-embed lagi
3. setiap member cluster di-score ulang terhadap canonical representation
4. event consistency guard dijalankan lagi per member

Threshold yang dipakai:

- `ISSUE_DETECTION_ASSIGNMENT_THRESHOLD`
- `ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD`

Relation per member:

- `CORE_EVENT`: similarity melewati assignment threshold dan tidak ada konflik eksplisit
- `RELATED_UPDATE`: similarity sedikit lebih rendah tetapi masih melewati borderline threshold dan punya case anchor yang sama
- `LOW_CONFIDENCE`: similarity borderline tanpa anchor kasus yang cukup kuat
- `REJECTED`: similarity rendah atau konflik kuat

Status assignment yang disimpan:

- `CORE_EVENT` dan `RELATED_UPDATE` disimpan sebagai `ASSIGNED`
- `LOW_CONFIDENCE` disimpan sebagai `LOW_CONFIDENCE`
- `REJECTED` tetap `PENDING`

`event_tokens_mismatch` tidak otomatis membuat member `LOW_CONFIDENCE`. Tanggal dan lokasi juga tidak strict, karena perkembangan kasus dapat terjadi pada hari dan tempat berbeda.

Log per member mencatat:

- `content_id`
- `similarity`
- `relation_type`
- `shared_case_anchors`
- `assignment_status`
- `assignment_reason`

Counter hasil `assigned` dihitung dari jumlah row yang benar-benar tersimpan sebagai `ASSIGNED` oleh repository.

Jadi content dengan topic sama tetapi subtopic berbeda atau tanggal jauh berbeda tidak langsung dilempar ke cluster yang sama.

### HDBSCAN

Clustering memakai:

- `min_cluster_size = ISSUE_DETECTION_CLUSTER_MIN_CONTENTS`
- `min_samples = ISSUE_DETECTION_HDBSCAN_MIN_SAMPLES`

Output penting dari HDBSCAN:

- `labels_`
- `probabilities_`
- `outlier_scores_`

Maknanya:

- `label = -1` berarti noise, tetap `PENDING`
- `probabilities_` mengukur seberapa kuat member berada di cluster
- `outlier_scores_` mengukur kecenderungan titik sebagai outlier

### Filter member pinggir

Sebelum cluster dianggap valid, member dengan:

- `cluster_probability < ISSUE_DETECTION_MEMBERSHIP_PROBABILITY_THRESHOLD`

dikeluarkan terlebih dulu.

Jika setelah pembersihan anggota tersisa kurang dari minimum cluster size, cluster ditolak.

### Validasi cluster

Cluster hanya diterima jika lolos seluruh aturan berikut:

1. anggota tersisa minimal `ISSUE_DETECTION_CLUSTER_MIN_CONTENTS`
2. cohesion cluster >= `ISSUE_DETECTION_CLUSTER_COHESION_THRESHOLD`
3. dominant subtopic ratio >= `ISSUE_DETECTION_CLUSTER_DOMINANT_SUBTOPIC_RATIO_THRESHOLD`
4. duplicate dominance <= `ISSUE_DETECTION_DUPLICATE_DOMINANCE_THRESHOLD`

#### Cohesion

Cohesion dihitung sebagai rata-rata cosine similarity semua pasangan member di cluster:

```text
cohesion = average(cosine(member_i, member_j)) untuk semua pasangan i < j
```

Semakin tinggi cohesion, semakin rapat dan konsisten cluster-nya.

#### Dominant subtopic ratio

Karena grouping sudah dilakukan per subtopic, metrik ini dipakai sebagai guard tambahan:

```text
dominant_subtopic_ratio = jumlah member dengan subtopic expected / total member
```

#### Duplicate dominance

Dipakai untuk menolak cluster yang terlalu didominasi caption yang nyaris sama. Ini membantu mencegah satu spam wave atau duplikasi masif langsung dianggap issue yang sehat.

## Pemilihan Representative Captions

LLM hanya menerima caption representatif dan profil cluster ringkas agar token tetap hemat.

Jumlah caption:

- cluster `<= 5`: semua caption
- cluster `6-15`: maksimal 5 caption
- cluster `> 15`: maksimal `ISSUE_DETECTION_REPRESENTATIVE_MAX`

Sinyal pemilihan:

- kedekatan ke centroid
- skor informasi caption
- keterwakilan `main_entity`
- konteks update/perkembangan kasus
- anggota dekat batas cluster

Prinsipnya:

- dekat ke pusat cluster
- cukup deskriptif
- tidak saling duplikat

## LLM Output dan Pembuatan Issue

LLM tidak diminta membuat issue lengkap dengan assignment member. LLM hanya memberi metadata ringkas:

```json
{
  "issue_name": "",
  "issue_scope": "ONGOING_CASE",
  "is_valid_issue": true,
  "is_single_event": false,
  "event_type": "",
  "canonical_event_summary": "",
  "reason": ""
}
```

Jika `is_valid_issue = false`:

- cluster tidak membuat issue baru
- member biasanya menjadi `LOW_CONFIDENCE` atau tetap `PENDING`, tergantung jalur handling cluster tersebut

Jika `is_valid_issue = true`:

1. backend membuat `issue representation text` dari:
   - `issue_name`
   - `canonical_event_summary`
   - ringkasan event metadata dari database
2. text itu di-encode menjadi `issue_representation_embedding`
3. setiap member cluster dihitung ulang similarity-nya terhadap representation ini
4. setiap member diberi relation type: `CORE_EVENT`, `RELATED_UPDATE`, `LOW_CONFIDENCE`, atau `REJECTED`

## Re-scoring Member Setelah LLM

Ini lapisan penting agar seluruh cluster tidak otomatis dapat issue yang sama.

Aturan:

- `similarity >= ISSUE_DETECTION_ASSIGNMENT_THRESHOLD` dan tidak ada konflik eksplisit -> `CORE_EVENT`, disimpan sebagai `ASSIGNED`
- `ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD <= similarity < ISSUE_DETECTION_ASSIGNMENT_THRESHOLD` dan punya shared case anchor -> `RELATED_UPDATE`, disimpan sebagai `ASSIGNED`
- similarity borderline tanpa shared case anchor -> `LOW_CONFIDENCE`
- `similarity < ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD` -> tetap `PENDING`

Akibatnya:

- satu cluster valid belum tentu membuat semua anggotanya assigned
- member update kasus tetap bisa assigned walau bukan core event yang sama persis
- member yang punya konflik eksplisit tetap tertahan

Issue baru hanya dibuat jika jumlah member `ASSIGNED` setelah rescoring tetap memenuhi minimum cluster size.

## Threshold Semantics

Ringkasan arti threshold utama:

- `ISSUE_DETECTION_ASSIGNMENT_THRESHOLD`
  - ambang assignment tegas
- `ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD`
  - ambang area abu-abu untuk `LOW_CONFIDENCE`
- `ISSUE_DETECTION_MEMBERSHIP_PROBABILITY_THRESHOLD`
  - ambang untuk membuang member cluster yang terlalu pinggir
- `ISSUE_DETECTION_CLUSTER_COHESION_THRESHOLD`
  - ambang kerapatan cluster
- `ISSUE_DETECTION_CLUSTER_DOMINANT_SUBTOPIC_RATIO_THRESHOLD`
  - ambang konsistensi subtopic
- `ISSUE_DETECTION_DUPLICATE_SIMILARITY_THRESHOLD`
  - acuan mendeteksi member yang terlalu mirip
- `ISSUE_DETECTION_DUPLICATE_DOMINANCE_THRESHOLD`
  - batas seberapa besar cluster boleh didominasi near-duplicate
- `ISSUE_DETECTION_REPRESENTATIVE_MAX`
  - batas maksimal caption representatif untuk cluster besar
- `ISSUE_DETECTION_CAPTION_MAX_CHARS`
  - batas karakter per caption yang dikirim ke LLM issue generation
- `ISSUE_DETECTION_TOTAL_CAPTION_MAX_TOKENS`
  - estimasi batas total token caption dalam payload LLM
- `ISSUE_DETECTION_CLUSTER_PROFILE_MAX_TOKENS`
  - estimasi batas token profil cluster ringkas
- `ISSUE_DETECTION_LLM_MODEL`
  - model LLM khusus issue generation dan merge validator; default `MiniMax-M2.7-highspeed`
- `ISSUE_GENERATION_MAX_TOKENS`
  - legacy config; jalur LLM issue generation sekarang memakai `ISSUE_DETECTION_LLM_MAX_OUTPUT_TOKENS`
- `ISSUE_DETECTION_LLM_MAX_OUTPUT_TOKENS`
  - batas output token normal untuk issue generation dan merge validator
- `ISSUE_DETECTION_LLM_RECOVERY_MAX_OUTPUT_TOKENS`
  - batas output token untuk satu retry khusus saat `reasoning_budget_exhausted`; harus lebih besar dari budget normal
- `ISSUE_REFINEMENT_SIMILARITY_HIGH`
  - threshold event representation atas; tetap membutuhkan edge anchor yang cukup
- `ISSUE_REFINEMENT_SIMILARITY_LOW`
  - threshold event representation bawah; membutuhkan edge anchor yang cukup
- `ISSUE_REFINEMENT_MEMBER_MIN_SIMILARITY`
  - threshold purity check untuk menentukan apakah member cukup coherent terhadap medoid jika memiliki edge anchor yang cukup
- `ISSUE_REFINEMENT_MIN_GROUP_SIZE`
  - minimum member refined group agar diteruskan ke preview/LLM

Nilai-nilai ini bukan angka universal. Mereka perlu dituning berdasarkan data nyata platform dan domain isu yang kamu monitor.

## Flow Pipeline

Pipeline berjalan manual melalui Celery task:

- `generate_pending_embeddings`
- `assign_existing_issues`
- `cluster_pending_contents`
- `generate_issues`
- `generate_cluster_preview_issues`
- `run_cluster_preview_pipeline`
- `run_issue_detection_pipeline`
- `update_issue_lifecycle`

Catatan: daftar di atas adalah daftar step/task yang tersedia. Flow normal Job 5 tidak menjalankan `assign_existing_issues`.

Visualisasi flow normal Job 5:

```text
Job 4 content enrichment sukses
        |
        v
generate_pending_embeddings
        |
        v
cluster_pending_contents
        |
        v
generate_issues
        |
        +--> cluster valid -> LLM metadata -> SAME EVENT gate
        |                         |
        |                         +--> same event existing issue -> REUSE_EXISTING
        |                         |
        |                         +--> no same event existing issue -> CREATE_NEW
        |                         |
        |                         +--> invalid/too few accepted members -> LOW_CONFIDENCE/PENDING
        |
        +--> pending 1-2 content -> MICRO_CLUSTER -> stricter SAME EVENT gate
                                  |
                                  +--> strong same event -> REUSE_EXISTING
                                  |
                                  +--> weak/different event -> LOW_CONFIDENCE/PENDING
        |
        v
detect_and_merge_existing_issues
        |
        v
update_issue_lifecycle
        |
        v
Job 7 issue_metrics_refresh
```

### 1. Generate Embeddings

Mengambil kandidat yang:

- belum punya embedding selesai, atau
- perlu diproses ulang bila `force_reprocess = true`

Output disimpan ke `social_content_embeddings`.

### 2. Cluster Pending Contents

Clustering hanya mengambil content yang:

- embedding `COMPLETED`
- assignment `PENDING`, atau `LOW_CONFIDENCE` dengan `cluster_retry_count < ISSUE_DETECTION_LOW_CONFIDENCE_CLUSTER_RETRY_LIMIT`
- `issue_id is null`

Backfill dan clustering dipisah:

- `ISSUE_DETECTION_BACKFILL_DAYS=365` untuk cakupan histori
- `ISSUE_DETECTION_CLUSTER_WINDOW_DAYS=7` untuk ukuran window cluster
- `ISSUE_DETECTION_CLUSTER_STEP_DAYS=7` untuk pergeseran window

Clustering berjalan per:

- `primary_topic`
- `subtopic`
- time window

Algoritme:

- `HDBSCAN`
- `min_cluster_size = ISSUE_DETECTION_CLUSTER_MIN_CONTENTS`
- `min_samples = ISSUE_DETECTION_HDBSCAN_MIN_SAMPLES`

Noise dengan label `-1` tetap `PENDING`.

Cluster valid harus lolos:

- anggota minimal 3
- cohesion di atas threshold
- dominant subtopic ratio di atas threshold
- member dengan `cluster_probability` rendah dikeluarkan dulu
- duplicate dominance tidak boleh terlalu tinggi

### 3. Generate Issues

Untuk cluster valid, backend memilih caption representatif secara dinamis:

- cluster `<= 5`: semua caption
- cluster `6-15`: maksimal 5 caption
- cluster `> 15`: maksimal `ISSUE_DETECTION_REPRESENTATIVE_MAX`, default 7

Caption dipilih agar beragam:

- dekat centroid
- paling informatif
- mewakili `main_entity`
- memuat update/perkembangan kasus
- dekat batas cluster

Payload LLM juga menyertakan profil seluruh cluster: top entities, top locations, rentang tanggal, topic/subtopic, dan cluster size.

Caption itu dikirim ke LLM untuk menghasilkan JSON:

- `issue_name`
- `issue_scope`
- `is_valid_issue`
- `is_single_event`
- `event_type`
- `canonical_event_summary`

Scope yang valid adalah:

- `SPECIFIC_EVENT`
- `ONGOING_CASE`
- `EVENT_SERIES`
- `GENERAL_ISSUE`

Jika LLM menyatakan cluster valid, backend belum langsung assign semua member.

Backend membentuk issue representation embedding dari:

- `issue_name`
- `canonical_event_summary`
- `event_type`
- metadata event dari database

Lalu tiap member cluster dihitung similarity-nya ke representation ini:

- `CORE_EVENT` -> `ASSIGNED`
- `RELATED_UPDATE` -> `ASSIGNED`
- `LOW_CONFIDENCE` -> `LOW_CONFIDENCE`
- `REJECTED` -> `PENDING`

Issue baru hanya dibuat jika jumlah member valid yang `ASSIGNED` tetap memenuhi minimal cluster size.

Sebelum membuat issue baru, backend mencari kandidat issue existing memakai similarity terhadap `canonical_embedding` dan `centroid_embedding`. Candidate ini hanya boleh dipakai ulang jika SAME EVENT gate lolos:

- semantic similarity melewati threshold
- tidak ada hard event conflict
- ada anchor event/case yang cukup, misalnya same parent event, identifying detail, same location plus compatible event type/context/date, atau entity plus konteks event yang kuat

Untuk localized/geographic event, perbedaan lokasi jelas seperti Jakarta vs Nepal menjadi hard conflict bila event-nya lokal, misalnya kebakaran, banjir, gempa, longsor, kecelakaan, ledakan, evakuasi, atau tsunami.

Jika cluster diputuskan reuse `issue_id=A`, member cluster hanya boleh `ASSIGNED` ke Issue A atau turun menjadi `LOW_CONFIDENCE`/`PENDING` sebagai outlier. Tahap ini tidak mencari nearest issue lain untuk member individual.

Jika HDBSCAN tidak menghasilkan cluster cukup besar, `generate_issues` dapat membuat `MICRO_CLUSTER` dari 1-2 pending content. Micro-cluster memakai gate lebih ketat dan hanya boleh reuse issue existing bila evidence SAME EVENT sangat kuat. Micro-cluster yang tidak lolos tidak membuat issue baru dari singleton.

### 4. Cluster Preview Pipeline

UI manual utama memakai step `run_cluster_preview_pipeline`.

Step ini menjalankan:

1. `generate_pending_embeddings`
2. clustering pending content
3. simpan hasil cluster ke `social_issue_cluster_runs`, `social_issue_cluster_snapshots`, dan `social_issue_cluster_snapshot_members`

Step ini belum membuat issue. Tujuannya agar user bisa review cluster dulu.

Snapshot preview menyimpan explicit member dari final refined cluster, bukan mengambil ulang semua member raw/coarse HDBSCAN berdasarkan `cluster_id`. Jika logic refinement berubah, snapshot lama tidak ikut berubah otomatis. Untuk QA setelah perubahan logic, buat preview run baru atau gunakan `force_reprocess=true` agar UI tidak masih menampilkan hasil run lama.

Endpoint preview:

```text
GET /issue-detection/clusters/preview?platform=instagram&limit=40
```

Default limit sekarang 40 dan UI menyediakan input `Limit`. Backend tetap clamp:

```text
1 <= limit <= 100
```

### 5. Generate Cluster Preview Issues

Step `generate_cluster_preview_issues` dipakai oleh tombol:

- `Generate Selected`
- `Generate All`
- `Generate This Cluster`

Jika request membawa `cluster_ids`, backend hanya memproses cluster terpilih. Generate satu cluster tidak lagi menandai seluruh run sebagai selesai selama masih ada snapshot `PREVIEW`.

Run preview baru ditandai `COMMITTED` jika sudah tidak ada snapshot `PREVIEW` tersisa.

Status snapshot setelah generate:

- `GENERATED`: cluster berhasil membuat issue baru atau assign ke existing issue
- `REJECTED`: LLM menilai cluster bukan issue valid, atau rescoring member kurang dari minimum
- `FAILED`: LLM gagal setelah retry

Jika snapshot `REJECTED`, `rejection_reason` ditampilkan di detail Cluster Preview.

Setelah generate preview cluster selesai, backend juga menjalankan `detect_and_merge_existing_issues` agar issue duplikat yang baru terbentuk bisa langsung digabung jika memenuhi aturan merge.

## Worked Example Singkat

Misal ada 8 content dengan:

- `primary_topic = LAW_CRIME`
- `subtopic = CORRUPTION`
- timestamp dalam rentang 7 hari yang overlap

Flow sederhananya:

1. 8 content di-embed
2. 8 content masuk clustering karena belum punya `issue_id`
3. HDBSCAN membentuk 1 cluster label `2` dengan 5 member, sementara 3 content lain tetap `PENDING`/noise untuk run berikutnya
4. 1 member cluster punya probability rendah dan dikeluarkan
5. tersisa 4 member, cohesion dan subtopic ratio lolos
6. 4 caption dipilih karena cluster `<= 5`, dan profil cluster ikut dikirim ke LLM
7. LLM memberi:
   - `issue_name = "Kasus Febrie Adriansson di Jampidsus"`
   - `issue_scope = "ONGOING_CASE"`
   - `is_valid_issue = true`
   - `is_single_event = false`
8. backend mencari kandidat issue existing dan menjalankan SAME EVENT gate
9. jika kandidat existing adalah kasus Febrie yang sama, cluster reuse issue tersebut; jika tidak, issue baru dibuat setelah member valid cukup
10. similarity tiap member terhadap selected issue representation dihitung:
    - 2 member menjadi `CORE_EVENT` -> `ASSIGNED`
    - 1 member menjadi `RELATED_UPDATE` -> `ASSIGNED`
    - 1 member menjadi `LOW_CONFIDENCE`
11. karena ada minimal 3 member `ASSIGNED`, keputusan cluster dipersist sebagai reuse existing atau create new

Output akhirnya:

- 1 row baru di `social_issues` jika tidak ada existing issue SAME EVENT, atau reuse issue lama jika gate lolos
- 3 row assignment `ASSIGNED`
- 1 row assignment `LOW_CONFIDENCE`

Ini menjelaskan kenapa:

- cluster valid tidak selalu berarti seluruh member masuk issue
- issue baru bisa terbentuk tanpa harus memaksa seluruh cluster dianggap satu cerita yang sama

## Merge Existing Issues

Setelah cluster/micro-cluster selesai reuse atau create issue, backend menjalankan pass `detect_and_merge_existing_issues`.

Tujuannya:

- mendeteksi issue aktif yang sudah terlanjur dibuat terpisah
- menggabungkan issue yang sebenarnya satu kasus berjalan atau satu seri event
- tetap mencegah false merge untuk narasi mirip tetapi kasusnya berbeda

Kandidat merge diambil dari issue:

- `status in ('ACTIVE', 'COOLING_DOWN')`
- `last_seen_at` masih dalam `ISSUE_DETECTION_MERGE_WINDOW_DAYS`
- `centroid_embedding is not null`

Window merge sengaja dipisah dari candidate assignment window:

- `ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS`, default 7 hari, dipakai untuk mencari kandidat issue existing pada reuse cluster/micro-cluster
- `ISSUE_DETECTION_MERGE_WINDOW_DAYS`, default 90 hari, dipakai untuk membandingkan issue existing dengan issue existing
- `ISSUE_DETECTION_REOPEN_WINDOW_DAYS`, default 14 hari, dipakai sebagai fallback untuk memeriksa issue `CLOSED` yang masih relatif baru ketika tidak ada match valid dari `ACTIVE`/`COOLING_DOWN`

Alasannya: kasus `ONGOING_CASE` bisa punya update berjarak lebih dari 7 hari, misalnya `OTT` lalu `penyidikan`.

Merge window juga anchored ke waktu job berjalan. Kandidat merge memakai `last_seen_at >= now() - ISSUE_DETECTION_MERGE_WINDOW_DAYS`, bukan dihitung dari issue terakhir yang ada di database.

Sinyal merge:

- `primary_topic` harus sama
- subtopic harus compatible, atau boleh beda jika ada shared case anchor dan salah satu issue `ONGOING_CASE`
- similarity `canonical_embedding`
- similarity `centroid_embedding`
- event consistency
- shared case anchors seperti entity, lokasi, tanggal event, dan konteks event

Urutan keputusan merge:

```text
candidate retrieval via embedding/window
        -> case-anchor compatibility
        -> conflict detection
        -> merge score + conflict penalties
        -> AUTO_MERGE / MERGE_CANDIDATE / DO_NOT_MERGE
```

Embedding similarity dipakai untuk menemukan kandidat yang perlu dibandingkan, tetapi tidak cukup untuk membuktikan dua issue adalah kasus yang sama.

Aturan shared case anchor:

- `entity` hanya shared jika `main_entity` atau `related_entities` benar-benar overlap/compatible
- `location` hanya shared jika `location`, `primary_location`, atau `locations` overlap/compatible
- `event_date` shared jika tanggal atau range tanggal consistent/loose
- `event_context` shared jika token event overlap cukup kuat, bukan hanya satu token generik
- anchor yang punya conflict terkait akan dibuang dari `shared_case_anchors`

Invariant yang harus dijaga:

- `shared_case_anchors` tidak boleh berisi `entity` jika ada `main_entity_mismatch`
- `shared_case_anchors` tidak boleh berisi `location` jika ada `location_mismatch`
- `shared_case_anchors` tidak boleh berisi `event_context` jika ada `event_tokens_mismatch`

Hard case conflict:

- kombinasi `main_entity_mismatch + location_mismatch` berarti beda case anchor utama dan harus `DO_NOT_MERGE`
- kombinasi `main_entity_mismatch + event_tokens_mismatch` juga hard reject
- kombinasi `location_mismatch + event_tokens_mismatch + event_date_far` juga hard reject

Satu mismatch tunggal tidak selalu hard reject karena satu `ONGOING_CASE` bisa punya actor/lokasi penyebutan berbeda. Contoh yang masih bisa compatible: issue Raja Juli terkait HPT dengan update yang menyebut Suhardiman Amby, selama related entities/event/location menunjukkan kasus yang sama.

`merge_score` menghitung kontribusi dari:

- semantic similarity gabungan canonical dan centroid
- `canonical_similarity`
- `centroid_similarity`
- entity
- related entities
- event tokens
- location
- event date
- event type
- topic
- subtopic
- conflict penalties

Konflik seperti `main_entity_mismatch`, `location_mismatch`, `event_tokens_mismatch`, `event_date_far`, dan `subtopic_mismatch_penalty` menurunkan score. Karena itu pair dengan similarity tinggi tetapi case anchor utama berbeda tidak boleh tetap tinggi hanya karena embedding mirip.

Keputusan:

- `AUTO_MERGE`: langsung merge
- `MERGE_CANDIDATE`: validasi dengan LLM merge validator
- `DO_NOT_MERGE`: dicatat atau dilewati

`AUTO_MERGE` hanya boleh terjadi jika similarity tinggi, case anchor compatible, dan tidak ada meaningful conflict. `MERGE_CANDIDATE` dikirim ke LLM validator dengan metadata issue-level saja, lalu hanya dieksekusi sebagai merge jika validator mengembalikan `MERGE`. Jika validator tidak tersedia/gagal atau hasilnya tetap ambigu, pair dicatat sebagai `MERGE_CANDIDATE` tanpa memanggil eksekusi merge. `DO_NOT_MERGE` menjadi guard untuk run berikutnya.

LLM merge validator hanya dipanggil untuk pair dengan keputusan awal `MERGE_CANDIDATE`:

```text
_issue_merge_decision()
        -> AUTO_MERGE      -> merge tanpa LLM
        -> DO_NOT_MERGE    -> tidak merge tanpa LLM
        -> MERGE_CANDIDATE -> validasi LLM
```

Payload LLM tidak mengirim seluruh content/member issue. Payload hanya berisi metadata issue-level:

```json
{
  "instruction": "Validate whether these two social-media issues describe the same ongoing case or event series...",
  "left_issue": {
    "issue_id": 40,
    "name": "Nama issue kiri",
    "canonical_event_summary": "Ringkasan canonical issue kiri",
    "issue_scope": "ONGOING_CASE",
    "topic": "LAW_CRIME",
    "subtopic": "CORRUPTION",
    "event_type": "dugaan suap pelepasan kawasan hutan HPT",
    "main_entity": "Raja Juli Antoni",
    "related_entities": ["KPK", "Bupati Kuantan Singingi"],
    "location": "Kuantan Singingi",
    "primary_location": "Kuantan Singingi",
    "locations": ["Kuantan Singingi"],
    "event_date": "2026-08-13",
    "event_start_date": "2026-08-12",
    "event_end_date": "2026-08-14",
    "member_count": 4
  },
  "right_issue": {
    "issue_id": 56,
    "name": "Nama issue kanan",
    "canonical_event_summary": "Ringkasan canonical issue kanan",
    "issue_scope": "SPECIFIC_EVENT",
    "topic": "LAW_CRIME",
    "subtopic": "PUBLIC_ORDER",
    "event_type": "pembakaran ruang rapat",
    "main_entity": "pegawai Diskominfo Kukar",
    "related_entities": [],
    "location": "Kutai Kartanegara",
    "primary_location": "Kutai Kartanegara",
    "locations": ["Kutai Kartanegara", "Kukar"],
    "event_date": null,
    "event_start_date": null,
    "event_end_date": null,
    "member_count": 3
  },
  "scores": {
    "merge_score": 0.8,
    "canonical_similarity": 0.9,
    "centroid_similarity": 0.9,
    "score_components": {
      "semantic_similarity": 0.54,
      "canonical_similarity": 0.36,
      "centroid_similarity": 0.18,
      "entity": 0.24,
      "related_entities": 0.04,
      "event_tokens": 0.12,
      "location": 0.1,
      "event_date": 0.06,
      "event_type": 0.04,
      "topic": 0.03,
      "subtopic": 0.03,
      "conflict_penalties": 0.0
    },
    "shared_case_anchors": ["entity", "event_context"],
    "conflict_reasons": []
  },
  "allowed_decisions": ["MERGE", "DO_NOT_MERGE"]
}
```

LLM harus mengembalikan JSON ringkas tanpa reasoning panjang:

```json
{"decision":"MERGE","confidence":0.97}
```

atau:

```json
{"decision":"DO_NOT_MERGE","confidence":0.99}
```

Mapping hasil validator:

- `MERGE` -> dieksekusi sebagai merge
- `DO_NOT_MERGE` -> dicatat sebagai `DO_NOT_MERGE`
- response invalid, timeout, provider error, atau decision lain -> tetap `MERGE_CANDIDATE` dan tidak merge

Contoh false merge yang harus ditolak:

- issue `Tolak pasang bendera Merah Putih oleh tukang cukur Rancabungur`
- issue `Pegawai Diskominfo Kukar bakar ruang rapat karena perundungan`

Walaupun semantic similarity tinggi, pair ini harus `DO_NOT_MERGE` karena entity, location, dan event tokens berbeda. Output seperti `shared_case_anchors = ["entity", "location"]` bersamaan dengan `main_entity_mismatch` dan `location_mismatch` dianggap kontradiktif dan tidak boleh muncul.

Saat merge:

- row issue tidak dihapus
- survivor dipilih dari issue dengan member/content count lebih besar; jika seri, ID lebih kecil menang
- assignment content source dipindah ke survivor
- source issue menjadi `MERGED`
- `merged_into_issue_id` source menunjuk survivor
- metadata survivor di-refresh dari gabungan content
- audit masuk ke `social_issue_merge_history`

Field `name`, `issue_scope`, `primary_topic`, `subtopic`, `event_type`, `canonical_event_summary`, dan `prompt_version` survivor tidak otomatis diregenerasi saat merge. Regenerasi nama/summary dengan LLM belum dilakukan agar tidak menambah konsumsi token.

## Backfill Mode

UI issue detection punya `backfill mode`.

Mode ini dipakai untuk:

- memproses histori sampai `ISSUE_DETECTION_BACKFILL_DAYS`
- tetapi tetap dipecah menjadi window cluster kecil yang overlap

Backfill mode tetap anchored ke `now()` saat job berjalan. Artinya cakupan histori adalah `now() - ISSUE_DETECTION_BACKFILL_DAYS` sampai `now()`, berdasarkan `published_at` content dan fallback ke `created_at`.

Mode rutin tanpa backfill:

- fokus ke window cluster aktif terbaru
- lebih cocok untuk operasi harian

## Issue Detection Page

Halaman `Issue Detection` sekarang memiliki:

- tab `Pipeline`
- tab `Cluster Preview`
- tab `Issues`

Di tab `Pipeline` tersedia:

- `Batch Size`
- `Force reprocess`
- `Backfill mode`
- tombol `Run Until Cluster Preview`
- kartu `Issue Metrics` dengan last refresh, status, duration, issues scored, dan tombol `Refresh Issue Metrics`
- advanced manual steps
- `Recent Jobs`

Di `Recent Jobs`, kolom `Rejected` menampilkan jumlah cluster yang ditolak dan reason pertama dari `result_json.rejected_clusters`. Kolom `Error` hanya untuk job yang gagal exception.

Di tab `Cluster Preview` tersedia:

- ringkasan jumlah cluster dan content
- input `Limit` untuk jumlah cluster preview yang diambil, default 40, maksimum 100
- tombol `Refresh Preview`
- tombol `Generate Selected`
- tombol `Generate All`
- drawer detail cluster dengan metrics, representative captions, members, status, dan `Rejection Reason` jika ada

Di drawer detail cluster:

- `Generate This Cluster` hanya aktif untuk snapshot `PREVIEW`
- cluster `REJECTED` akan menampilkan alasan penolakan jika tersimpan

Di tab `Issues` tersedia:

- daftar issue terdeteksi
- detail issue
- list content yang masuk ke issue tersebut

## Konfigurasi Environment

Variable penting:

```env
ISSUE_DETECTION_EMBEDDING_MODEL=intfloat/multilingual-e5-small
ISSUE_DETECTION_EMBEDDING_VERSION=issue-embedding-v1
ISSUE_DETECTION_ASSIGNMENT_VERSION=issue-assignment-v1
ISSUE_DETECTION_PROMPT_VERSION=issue-generation-v1
ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS=7
ISSUE_DETECTION_MERGE_WINDOW_DAYS=90
ISSUE_DETECTION_REOPEN_WINDOW_DAYS=14
ISSUE_DETECTION_BACKFILL_DAYS=365
ISSUE_DETECTION_CLUSTER_WINDOW_DAYS=7
ISSUE_DETECTION_CLUSTER_STEP_DAYS=7
ISSUE_DETECTION_ASSIGNMENT_THRESHOLD=0.82
ISSUE_DETECTION_EXISTING_ISSUE_THRESHOLD=0.88
ISSUE_DETECTION_NEW_ISSUE_MEMBER_THRESHOLD=0.88
ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD=0.72
ISSUE_DETECTION_CENTROID_UPDATE_THRESHOLD=0.88
ISSUE_DETECTION_CLUSTER_MIN_CONTENTS=3
ISSUE_DETECTION_HDBSCAN_MIN_SAMPLES=2
ISSUE_DETECTION_MEMBERSHIP_PROBABILITY_THRESHOLD=0.45
ISSUE_DETECTION_CLUSTER_COHESION_THRESHOLD=0.78
ISSUE_DETECTION_CLUSTER_P10_SIMILARITY_THRESHOLD=0.78
ISSUE_DETECTION_CLUSTER_DOMINANT_SUBTOPIC_RATIO_THRESHOLD=0.6
ISSUE_DETECTION_LOW_CONFIDENCE_CLUSTER_RETRY_LIMIT=3
ISSUE_DETECTION_SUBCLUSTER_DISTANCE_THRESHOLD=0.16
ISSUE_DETECTION_SUBCLUSTER_MIN_CONTENTS=2
ISSUE_REFINEMENT_SIMILARITY_HIGH=0.88
ISSUE_REFINEMENT_SIMILARITY_LOW=0.72
ISSUE_REFINEMENT_MEMBER_MIN_SIMILARITY=0.70
ISSUE_REFINEMENT_MIN_GROUP_SIZE=3
ISSUE_DETECTION_DUPLICATE_SIMILARITY_THRESHOLD=0.96
ISSUE_DETECTION_DUPLICATE_DOMINANCE_THRESHOLD=0.6
ISSUE_DETECTION_LLM_MODEL=MiniMax-M2.7-highspeed
ISSUE_DETECTION_REASONING_ENABLED=true
ISSUE_DETECTION_REASONING_DISABLE_MODE=none
ISSUE_DETECTION_REPRESENTATIVE_MAX=7
ISSUE_DETECTION_CAPTION_MAX_CHARS=800
ISSUE_DETECTION_TOTAL_CAPTION_MAX_TOKENS=1200
ISSUE_DETECTION_CLUSTER_PROFILE_MAX_TOKENS=250
ISSUE_DETECTION_LLM_MAX_OUTPUT_TOKENS=1000
ISSUE_DETECTION_LLM_RECOVERY_MAX_OUTPUT_TOKENS=1800
ISSUE_DETECTION_MAX_EMBEDDINGS_PER_RUN=200
ISSUE_DETECTION_MAX_ASSIGNMENTS_PER_RUN=500
ISSUE_DETECTION_MAX_CLUSTER_CONTENTS_PER_TOPIC=500
ISSUE_DETECTION_MAX_CLUSTERS_PER_RUN=40
ISSUE_DETECTION_MAX_RETRIES=2
ISSUE_DETECTION_COOLING_DOWN_AFTER_HOURS=24
ISSUE_DETECTION_CLOSE_AFTER_HOURS=72
ISSUE_GROWTH_WINDOW_HOURS=6
ISSUE_GROWTH_BASELINE_FLOOR=5
ISSUE_RAPID_MIN_CURRENT_COUNT=30
ISSUE_RAPID_MIN_ABSOLUTE_GROWTH=20
ISSUE_RAPID_MIN_GROWTH_RATE=1.0
ISSUE_RISING_MIN_CURRENT_COUNT=15
ISSUE_RISING_MIN_GROWTH_RATE=0.3
ISSUE_DECLINING_MAX_GROWTH_RATE=-0.3
ISSUE_PRIORITY_VOLUME_SOFT_CAP=100
ISSUE_PRIORITY_ENGAGEMENT_SOFT_CAP=10000
ISSUE_PRIORITY_RECENCY_HALF_LIFE_HOURS=24
```

## Operasional

Jika menjalankan secara lokal tanpa Docker:

```bash
cd apps/api
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[issue-detection]" -c constraints.issue-detection-cpu.txt
alembic upgrade head
```

Jika menjalankan via Compose:

- dependency issue detection sudah ikut saat build image API
- tetapi migration tetap harus dijalankan ke database target

```bash
docker compose exec api alembic upgrade head
```
