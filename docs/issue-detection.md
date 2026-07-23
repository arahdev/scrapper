# Issue Detection

Dokumen ini menjelaskan feature `issue_detection` yang berjalan di `apps/api` dan ditampilkan di halaman `Issue Detection` pada dashboard web.

## Tujuan

Feature ini mengelompokkan `social_contents` yang sudah lolos `content_enrichment` menjadi issue operasional yang bisa dipantau, tanpa membuat microservice baru.

Tujuan utamanya:

- mencoba memasukkan content baru ke issue existing lebih dulu
- membuat issue baru hanya untuk content yang belum cocok
- menjaga assignment tetap selektif, bukan assign borongan seluruh cluster
- tetap memungkinkan issue berkembang menjadi issue baru bila angle/kejadian memang berbeda

## Kandidat Masuk

Content hanya ikut pipeline issue detection jika:

- `should_enrich = true`
- `primary_topic` dan `subtopic` tidak null
- enrichment terakhir berstatus `DONE`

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
- `cluster_id`
- `cluster_probability`
- `cluster_outlier_score`

Catatan:

- uniqueness ada di `(social_content_id, assignment_version)`
- jadi satu content hanya punya satu row assignment aktif per versi assignment

### `social_issues`

Menyimpan issue yang sudah terbentuk:

- `name`
- `issue_scope`
- `primary_topic`
- `subtopic`
- `centroid_embedding`
- `status`
- `first_seen_at`
- `last_seen_at`
- `content_count`
- `prompt_version`

Status issue:

- `ACTIVE`
- `COOLING_DOWN`
- `CLOSED`
- `MERGED`
- `SPLIT`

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

## Flow Pipeline

Pipeline berjalan manual melalui Celery task:

- `generate_pending_embeddings`
- `assign_existing_issues`
- `cluster_pending_contents`
- `generate_issues`
- `run_issue_detection_pipeline`
- `update_issue_lifecycle`

### 1. Generate Embeddings

Mengambil kandidat yang:

- belum punya embedding selesai, atau
- perlu diproses ulang bila `force_reprocess = true`

Output disimpan ke `social_content_embeddings`.

### 2. Assign Existing Issues

Sebelum clustering, content dicoba dulu ke issue existing yang:

- `ACTIVE` atau `COOLING_DOWN`
- `primary_topic` sama
- masih dalam `ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS`

Jika similarity melewati threshold:

- content langsung `ASSIGNED`
- issue lama di-update `last_seen_at`
- centroid issue bisa ikut di-update jika similarity tinggi

Konsekuensinya:

- content yang sudah `ASSIGNED` tidak ikut clustering rutin

### 3. Cluster Pending Contents

Clustering hanya mengambil content yang:

- embedding `COMPLETED`
- assignment `PENDING`
- `issue_id is null`

Backfill dan clustering dipisah:

- `ISSUE_DETECTION_BACKFILL_DAYS=365` untuk cakupan histori
- `ISSUE_DETECTION_CLUSTER_WINDOW_DAYS=7` untuk ukuran window cluster
- `ISSUE_DETECTION_CLUSTER_STEP_DAYS=3` untuk overlap window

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

### 4. Generate Issues

Untuk cluster valid, backend memilih maksimal 3 representative caption:

- dekat ke centroid
- cukup informatif
- tidak duplikat
- sebisa mungkin dari source berbeda

Caption itu dikirim ke LLM untuk menghasilkan JSON:

- `issue_name`
- `issue_scope`
- `is_valid_issue`

Jika LLM menyatakan cluster valid, backend belum langsung assign semua member.

Backend membentuk issue representation embedding dari:

- `issue_name`
- top 3 representative captions

Lalu tiap member cluster dihitung similarity-nya ke representation ini:

- di atas `ISSUE_DETECTION_ASSIGNMENT_THRESHOLD` -> `ASSIGNED`
- di atas borderline threshold -> `LOW_CONFIDENCE`
- di bawah itu -> tetap `PENDING`

Issue baru hanya dibuat jika jumlah member valid yang `ASSIGNED` tetap memenuhi minimal cluster size.

## Kenapa Tidak Ada Dedup Issue Agresif

Sistem saat ini memang mempertimbangkan issue existing lewat step `assign_existing_issues`, tetapi tidak memaksa dedup issue baru secara agresif setelah LLM.

Alasannya:

- satu tokoh/topik yang sama bisa berkembang menjadi beberapa issue berbeda
- satu issue bisa bercabang ke angle, tindakan, atau perkembangan institusional yang memang perlu dipisah

Jadi strategi saat ini:

- cegah duplikasi kasar di level content-to-existing-issue
- biarkan issue baru terbentuk jika narasinya memang sudah bergeser

## Backfill Mode

UI issue detection punya `backfill mode`.

Mode ini dipakai untuk:

- memproses histori sampai `ISSUE_DETECTION_BACKFILL_DAYS`
- tetapi tetap dipecah menjadi window cluster kecil yang overlap

Mode rutin tanpa backfill:

- fokus ke window cluster aktif terbaru
- lebih cocok untuk operasi harian

## Issue Detection Page

Halaman `Issue Detection` sekarang memiliki:

- tab `Pipeline`
- tab `Issues`

Di tab `Pipeline` tersedia:

- `Batch Size`
- `Force reprocess`
- `Backfill mode`
- tombol per step dan `Run Pipeline`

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
ISSUE_DETECTION_BACKFILL_DAYS=365
ISSUE_DETECTION_CLUSTER_WINDOW_DAYS=7
ISSUE_DETECTION_CLUSTER_STEP_DAYS=3
ISSUE_DETECTION_ASSIGNMENT_THRESHOLD=0.82
ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD=0.72
ISSUE_DETECTION_CLUSTER_MIN_CONTENTS=3
ISSUE_DETECTION_HDBSCAN_MIN_SAMPLES=2
ISSUE_DETECTION_MEMBERSHIP_PROBABILITY_THRESHOLD=0.45
ISSUE_DETECTION_CLUSTER_COHESION_THRESHOLD=0.78
ISSUE_DETECTION_CLUSTER_DOMINANT_SUBTOPIC_RATIO_THRESHOLD=0.6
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
