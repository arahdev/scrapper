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

## Batch Evaluator

Evaluator batch membaca `DISTINCT social_content_enrichments.location`,
menjalankan `GeoNormalizer` secara sequential, lalu menulis CSV report. Command
ini read-only terhadap database aplikasi dan tidak menyimpan hasil normalisasi
ke tabel enrichment.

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
  --low-confidence-threshold 0.80 \
  --output /app/storage/geo_batch_test.csv
```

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
