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

### Output step `generate_pending_embeddings`

Input:

- content eligible yang belum punya embedding selesai

Output:

- row `COMPLETED` di `social_content_embeddings`
- row `PENDING` di `social_content_issue_assignments`
- embedding normalized untuk tiap content

### Output step `assign_existing_issues`

Input:

- content dengan embedding `COMPLETED`
- assignment `PENDING`
- issue existing aktif dalam candidate window

Output:

- `ASSIGNED` jika cukup mirip dengan issue existing
- `similarity` terisi
- `issue_id` terisi
- `last_seen_at` issue lama diperbarui

### Output step `cluster_pending_contents`

Input:

- content dengan embedding `COMPLETED`
- assignment `PENDING`
- `issue_id is null`

Output:

- `cluster_id`
- `cluster_probability`
- `cluster_outlier_score`

Belum ada `issue_id` di tahap ini. Clustering hanya membentuk kandidat cluster.

### Output step `generate_issues`

Input:

- cluster valid hasil tahap sebelumnya
- top 3 representative captions
- output JSON dari LLM

Output:

- bisa membuat row baru di `social_issues`
- tiap member cluster bisa berakhir sebagai:
  - `ASSIGNED`
  - `LOW_CONFIDENCE`
  - tetap `PENDING`

## Representasi Vektor dan Similarity

### Embedding content

Setiap caption `caption_clean` di-encode menjadi embedding menggunakan:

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

Field `social_content_issue_assignments.similarity` bisa diisi dari dua jalur:

1. `assign_existing_issues`
   - `similarity = cosine(content_embedding, issue_centroid_embedding lama)`
2. `generate_issues`
   - `similarity = cosine(content_embedding, issue_representation_embedding baru)`

Artinya `similarity` tidak selalu berarti kemiripan terhadap cluster centroid. Nilai itu selalu merepresentasikan kemiripan terhadap issue target pada jalur assignment yang dipakai.

## Cara Kerja `assign_existing_issues`

Step ini berjalan sebelum clustering agar issue lama bisa dipakai ulang bila masih relevan.

Filter issue existing:

- `status in ('ACTIVE', 'COOLING_DOWN')`
- `primary_topic` sama
- `last_seen_at` masih di dalam `ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS`

Algoritme:

1. ambil seluruh centroid issue existing untuk topic terkait
2. bangun `faiss.IndexFlatIP`
3. lakukan nearest-neighbor search
4. ambil skor tertinggi
5. jika skor melewati `ISSUE_DETECTION_ASSIGNMENT_THRESHOLD`, content langsung `ASSIGNED`

Jika similarity juga melewati `ISSUE_DETECTION_CENTROID_UPDATE_THRESHOLD`, centroid issue lama bisa ikut diperbarui dengan embedding content baru.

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

LLM hanya menerima maksimal 3 caption agar token tetap hemat.

Urutan pemilihan:

1. ranking member berdasarkan kedekatan ke centroid
2. beri bobot tambahan pada caption yang lebih informatif
3. buang candidate yang terlalu mirip dengan caption yang sudah terpilih
4. usahakan sumber/author berbeda bila memungkinkan

Prinsipnya:

- dekat ke pusat cluster
- cukup deskriptif
- tidak saling duplikat

## LLM Output dan Pembuatan Issue

LLM tidak diminta membuat issue lengkap dengan assignment member. LLM hanya memberi metadata ringkas:

```json
{
  "issue_name": "",
  "issue_scope": "",
  "is_valid_issue": true
}
```

Jika `is_valid_issue = false`:

- cluster tidak membuat issue baru
- member biasanya menjadi `LOW_CONFIDENCE` atau tetap `PENDING`, tergantung jalur handling cluster tersebut

Jika `is_valid_issue = true`:

1. backend membuat `issue representation text` dari:
   - `issue_name`
   - top 3 representative captions
2. text itu di-encode menjadi `issue_representation_embedding`
3. setiap member cluster dihitung ulang similarity-nya terhadap representation ini

## Re-scoring Member Setelah LLM

Ini lapisan penting agar seluruh cluster tidak otomatis dapat issue yang sama.

Aturan:

- `similarity >= ISSUE_DETECTION_ASSIGNMENT_THRESHOLD` -> `ASSIGNED`
- `ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD <= similarity < ISSUE_DETECTION_ASSIGNMENT_THRESHOLD` -> `LOW_CONFIDENCE`
- `similarity < ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD` -> tetap `PENDING`

Akibatnya:

- satu cluster valid belum tentu membuat semua anggotanya assigned
- hanya member yang masih konsisten terhadap issue hasil LLM yang benar-benar masuk issue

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

Nilai-nilai ini bukan angka universal. Mereka perlu dituning berdasarkan data nyata platform dan domain isu yang kamu monitor.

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

## Worked Example Singkat

Misal ada 8 content dengan:

- `primary_topic = LAW_CRIME`
- `subtopic = CORRUPTION`
- timestamp dalam rentang 7 hari yang overlap

Flow sederhananya:

1. 8 content di-embed
2. 3 content langsung cocok ke issue existing lama -> `ASSIGNED`
3. sisa 5 content masuk clustering
4. HDBSCAN membentuk 1 cluster label `2` dengan 5 member
5. 1 member punya probability rendah dan dikeluarkan
6. tersisa 4 member, cohesion dan subtopic ratio lolos
7. top 3 caption dipilih
8. LLM memberi:
   - `issue_name = "Penundaan diri Febrie Adriansson dari Jampidsus"`
   - `issue_scope = "SPECIFIC"`
   - `is_valid_issue = true`
9. issue representation dibuat dari nama issue + 3 caption
10. similarity tiap member terhadap representation dihitung:
    - 3 member >= threshold -> `ASSIGNED`
    - 1 member di area borderline -> `LOW_CONFIDENCE`
11. karena masih ada minimal 3 member assigned, issue baru dibuat

Output akhirnya:

- 1 row baru di `social_issues`
- 3 row assignment `ASSIGNED`
- 1 row assignment `LOW_CONFIDENCE`

Ini menjelaskan kenapa:

- cluster valid tidak selalu berarti seluruh member masuk issue
- issue baru bisa terbentuk tanpa harus memaksa seluruh cluster dianggap satu cerita yang sama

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
