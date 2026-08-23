# GeoNormalizer Standalone

`GeoNormalizer` menormalisasi field `location` secara deterministic memakai
database referensi `geo_reference`. Modul ini belum dipanggil otomatis oleh Job
4 atau flow enrichment.

## Entry Point

```python
from app.features.geo_normalizer import normalize_location

result = normalize_location("Jl. Godean KM 14, Sleman")
payload = result.to_dict()
```

Untuk test atau batch custom, inject repository sendiri:

```python
from app.features.geo_normalizer import GeoNormalizer

normalizer = GeoNormalizer(repository)
result = normalizer.normalize_location("Kota Makassar, Sulawesi Selatan")
```

## Flow

1. Pre-normalize dan parse raw location.
2. Deteksi `MULTI_LOCATION`, `FOREIGN`, dan `NOT_GEOGRAPHIC`.
3. Classify ke `ADMIN`, `STREET`, `PLACE`, `POI`, atau `NATURAL`.
4. Match admin region dengan urutan exact, normalized exact, alias, context, lalu fuzzy.
5. Match OSM untuk street/place/POI/natural dengan exact lalu fuzzy.
6. Reconstruct hierarchy dari `admin_regions.parent_code`.

## Config

API memakai database aplikasi dan database referensi terpisah:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/analytics
GEO_REFERENCE_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/geo_reference
```

## Threshold

- Admin fuzzy: `0.78`
- OSM fuzzy: `0.72`
- Ambiguous fuzzy gap: `0.04`

Jika kandidat fuzzy terlalu dekat dan tidak ada context admin, hasil menjadi
`AMBIGUOUS`, bukan asal memilih top-1.

## Status

- `MATCHED`: primary `location` berhasil di-resolve ke canonical entity/reference.
- `PARTIAL_MATCH`: primary `location` belum berhasil di-resolve, tetapi
  `location_context` berhasil di-resolve sebagai konteks wilayah. Status ini
  bukan `MATCHED` dan tidak boleh dipakai sebagai canonical primary location.
- `AMBIGUOUS`: primary `location` punya lebih dari satu kandidat yang belum
  cukup jelas.
- `UNRESOLVED`: primary `location` dan context yang tersedia belum cukup untuk
  menghasilkan match.
- `FOREIGN`, `NOT_GEOGRAPHIC`, `MULTI_LOCATION`: hasil klasifikasi non-match
  khusus.

## Batch Evaluator

Evaluator batch membaca `social_content_enrichments.location`, menjalankan
`GeoNormalizer` secara sequential, lalu menulis CSV report. Command ini
read-only terhadap database aplikasi, tidak menjalankan ulang Job 4, tidak
memanggil LLM, dan tidak menyimpan hasil normalisasi ke tabel enrichment.

Default sorting adalah data enrichment terbaru lebih dulu:
`processed_at desc`.

Jalankan di server/container API:

```bash
docker compose -f deploy/compose/docker-compose.yml exec api \
  python -m app.geo.batch_test \
  --limit 500 \
  --output /app/storage/geo_batch_test.csv
```

Opsi:

```bash
python -m app.geo.batch_test \
  --limit 500 \
  --seed 42 \
  --since 2026-08-20 \
  --low-confidence-threshold 0.80 \
  --output /app/storage/geo_batch_test.csv
```

`--seed` membuat sampling random deterministik. Tanpa `--seed`, evaluator
mengambil data terbaru berdasarkan `processed_at desc`.

Output utama:

```text
/app/storage/geo_batch_test.csv
```

Audit tambahan ditulis di folder yang sama:

```text
geo_batch_ambiguous.csv
geo_batch_unresolved.csv
geo_batch_low_confidence.csv
geo_batch_errors.csv
```

Kolom utama CSV:

```text
raw_location, geo_type, status, matched_name, match_method, confidence,
country, province, regency, district, village, street, osm_id,
locations_json, error
```

Jika ada error query database pada satu row, evaluator melakukan rollback
koneksi referensi lalu lanjut ke row berikutnya. Console juga menampilkan contoh
error terbanyak untuk membantu audit konfigurasi/table yang belum lengkap.

### Batch Evaluator Dengan Location Context

Gunakan mode A/B untuk mengukur dampak `location_context` tanpa menjalankan
ulang AI enrichment:

```bash
docker compose -f deploy/compose/docker-compose.yml exec api \
  python -m app.geo.batch_test \
  --limit 500 \
  --with-location-context \
  --ab-context \
  --output /app/storage/geo_batch_test.csv
```

Mode ini menjalankan record yang sama dua kali:

- A: `location` saja.
- B: `location + location_context`, dan `account_geo_context` sebagai weak prior
  jika target account memilikinya.

Tambahkan `--since YYYY-MM-DD` untuk membatasi data berdasarkan `processed_at`:

```bash
docker compose -f deploy/compose/docker-compose.yml exec api \
  python -m app.geo.batch_test \
  --limit 500 \
  --with-location-context \
  --ab-context \
  --since 2026-08-20 \
  --output /app/storage/geo_batch_test.csv
```

Kolom utama CSV mode A/B:

```text
social_content_id, location, location_context, account_geo_context,
status_without_context, status_with_context,
canonical_without_context, canonical_with_context,
score_without_context, score_with_context,
match_method_without_context, match_method_with_context,
context_changed_result, context_improved_result
```

Audit tambahan mode A/B:

```text
geo_batch_ambiguous.csv
geo_batch_unresolved.csv
geo_batch_low_confidence.csv
geo_batch_errors.csv
geo_batch_context_improved.csv
geo_batch_context_changed.csv
```

`context_improved_result=true` hanya untuk transisi seperti
`AMBIGUOUS -> MATCHED` atau `UNRESOLVED -> MATCHED`. Hasil
`MATCHED -> MATCHED` yang berubah canonical dihitung sebagai changed, bukan
otomatis improvement.

### Copy Output Dari Docker

Service `api` menyimpan `/app/storage` di named volume `scrapper_api_storage`.
Untuk menyalin file CSV hasil evaluator ke direktori host, jalankan dari root
project `scraping_data`:

```bash
mkdir -p storage/geo-batch-test

docker compose -f deploy/compose/docker-compose.yml cp \
  api:/app/storage/geo_batch_test.csv \
  storage/geo-batch-test/geo_batch_test.csv
```

Untuk menyalin semua file audit GeoNormalizer:

```bash
mkdir -p storage/geo-batch-test

for file in \
  geo_batch_test.csv \
  geo_batch_ambiguous.csv \
  geo_batch_unresolved.csv \
  geo_batch_low_confidence.csv \
  geo_batch_errors.csv \
  geo_batch_context_improved.csv \
  geo_batch_context_changed.csv
do
  docker compose -f deploy/compose/docker-compose.yml cp \
    "api:/app/storage/${file}" \
    "storage/geo-batch-test/${file}" || true
done
```

File `geo_batch_context_improved.csv` dan `geo_batch_context_changed.csv` hanya
ada setelah menjalankan evaluator dengan `--ab-context`.
