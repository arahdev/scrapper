# Content Services

Folder ini berisi logic domain untuk konten sosial yang tidak langsung menyentuh database. Untuk persistence tetap gunakan `app/repositories/`.

## Caption Cleaner

`caption_cleaner.py` menyiapkan nilai `caption_clean` dari `caption` mentah hasil job 2. Tujuannya adalah membuat caption lebih stabil untuk analisis lanjutan tanpa mengubah `caption` asli.

Entry point:

```python
from app.services.content.caption_cleaner import clean_caption

caption_clean = clean_caption(caption_raw)
```

Fungsi ini mengembalikan `str` jika masih ada konten bermakna, atau `None` jika caption hanya berisi noise seperti URL, mention, hashtag, dan boilerplate.

## Urutan Cleaning

Pipeline cleaning berjalan deterministik dengan urutan berikut:

1. `caption_raw`
2. Unicode normalization
3. Hapus invisible/control characters
4. Normalisasi line break
5. Hapus URL
6. Hapus simbol `@` dari mention
7. Hapus hashtag
8. Hapus boilerplate yang jelas
9. Dedup paragraf
10. Normalisasi whitespace
11. Ambil maksimal 3 paragraf
12. Batasi maksimal 1.500 karakter
13. `caption_cleaned`

## Definisi Aturan

Unicode normalization:
Menggunakan `NFKC` supaya variasi karakter kompatibel menjadi bentuk yang lebih konsisten. Contoh: bentuk full-width dan variasi simbol tertentu dinormalisasi sebelum proses regex.

Invisible/control characters:
Menghapus karakter kategori Unicode `Cc` dan `Cf`, kecuali line break dan tab yang masih dibutuhkan untuk struktur awal. Ini menangani karakter seperti zero-width space.

Line break:
Mengubah `\r\n`, `\r`, `U+2028`, dan `U+2029` menjadi `\n`. Gap beberapa baris kosong tetap dipakai untuk mendeteksi paragraf, tetapi output akhir dirapatkan menjadi maksimal satu newline.

URL:
Menghapus URL dengan skema `http://`, `https://`, `www.`, dan domain umum seperti `example.com/path`.

Mention:
Menghapus hanya simbol `@` pada mention sosial. Username tetap dipertahankan karena bisa berisi informasi penting. Contoh: `@username` menjadi `username`, `@brand.id` menjadi `brand.id`.

Hashtag:
Menghapus hashtag seperti `#promo`, `#berita`, dan `#brandCampaign`.

Boilerplate jelas:
Menghapus baris pendek yang jelas bersifat ajakan atau metadata, misalnya:

- `Link di bio`
- `Follow for more`
- `Ikuti untuk info lainnya`
- `Tag teman`
- `Like, comment, share`
- `DM untuk order`
- `Source:`

Dedup paragraf:
Menghapus paragraf duplikat berdasarkan fingerprint case-insensitive tanpa simbol. Dedup hanya berlaku di level paragraf agar cleaner tidak terlalu agresif membuang kalimat yang kebetulan mirip.

Whitespace:
Mengubah spasi/tab berulang menjadi satu spasi, membersihkan spasi di sekitar line break, dan melipat newline berulang menjadi satu newline.

Batas output:
Output dibatasi maksimal 3 paragraf dan 1.500 karakter. Jika melewati batas karakter, pemotongan memilih batas paragraf atau batas kata terdekat.

## Contoh

Input:

```text
Promo​ terbaru!!!
Cek detailnya di https://example.com/product @brand #promo

Link di bio

Promo​ terbaru!!!
Cek detailnya di https://example.com/product @brand #promo

Insight kedua tentang produk.

Insight ketiga tentang audiens.

Insight keempat tidak ikut.
```

Output:

```text
Promo terbaru!!! Cek detailnya di brand
Insight kedua tentang produk.
Insight ketiga tentang audiens.
```

Catatan:

- Zero-width space pada `Promo​` dihapus.
- URL dan hashtag dihapus.
- Simbol `@` pada mention dihapus, tetapi teks `brand` tetap disimpan.
- `Link di bio` dihapus karena boilerplate.
- Paragraf promo yang berulang hanya disimpan sekali.
- Paragraf keempat tidak ikut karena output dibatasi maksimal 3 paragraf.

## Integrasi Job 2

Job 2 menyimpan detail post lewat `upsert_post_details()` di `app/repositories/content_repository.py`.

Saat row detail post memiliki `caption`, repository akan:

1. Menyimpan nilai mentah ke kolom `social_contents.caption`.
2. Memanggil `clean_caption(caption_raw)`.
3. Menyimpan hasilnya ke kolom `social_contents.caption_clean`.

Dengan pola ini, data asli tetap tersedia untuk audit/debugging, sedangkan `caption_clean` siap dipakai oleh proses enrichment atau analisis berikutnya.

## Backfill Data Lama

Data yang sudah masuk sebelum cleaner aktif perlu dibackfill dengan cleaner Python yang sama. Jangan memakai SQL regex terpisah, karena hasilnya bisa berbeda dari logic production.

Command backfill:

```bash
cd apps/api
python -m app.services.content.caption_clean_backfill --dry-run
python -m app.services.content.caption_clean_backfill
```

Mode default hanya memproses row yang terlihat belum dibersihkan:

- `caption is not null`
- `caption_clean is null` atau `caption_clean = caption`

Ini cocok setelah migration `caption_clean` lama yang sempat mengisi `caption_clean = caption`.

Jika ingin menghitung ulang semua row yang punya `caption`, gunakan:

```bash
python -m app.services.content.caption_clean_backfill --refresh-all
```

Untuk dataset besar, ukuran batch bisa diatur:

```bash
python -m app.services.content.caption_clean_backfill --batch-size 1000
```

Output command berisi:

- `scanned`: jumlah row yang dibaca
- `changed`: jumlah row yang hasil clean-nya berbeda dari nilai sekarang
- `emptied`: jumlah row yang hasil clean-nya menjadi `NULL`
- `updated`: jumlah row yang benar-benar di-update
- `dry_run`: apakah command hanya simulasi

## Prinsip Maintenance

- Tambahkan pola boilerplate hanya jika bentuknya jelas dan berisiko rendah.
- Jangan menambahkan aturan yang menebak makna konten secara agresif.
- Pertahankan cleaner tanpa dependency eksternal kecuali ada kebutuhan kuat.
- Tambahkan test untuk setiap aturan baru di `tests/test_caption_cleaner.py`.
