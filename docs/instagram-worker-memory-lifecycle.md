# Instagram Worker Memory Lifecycle

Dokumen ini menjelaskan lifecycle memory Instagram worker setelah audit RAM. Tujuannya bukan membuat RSS selalu kembali ke cold baseline, tetapi menjaga agar resource yang mahal tetap reusable dan resource job-specific dilepas setelah crawl selesai.

## Ringkasan Keputusan

| Resource | Lifecycle | Alasan |
| --- | --- | --- |
| Process / Playwright | Long-lived | Menghindari biaya startup Playwright berulang. |
| Chromium browser | Long-lived | Browser tetap warm untuk job berikutnya. |
| Browser context | Long-lived authenticated session | Menjaga cookies, localStorage, dan session Instagram tetap tersedia. |
| Page | Per crawling job | Melepas DOM, JS heap, image/network resource, dan scroll state dari job sebelumnya. |
| DOM / raw page state | Per crawling job | Halaman Instagram yang sudah discroll bisa besar dan tidak perlu dipertahankan. |

Expected memory shape:

```text
cold
-> warm browser
-> crawl peak
-> page cleanup
-> stable warm baseline
```

## Kenapa Tidak Close Chromium Tiap Job?

Chromium startup dan authenticated session restore adalah operasi mahal. Kalau seluruh browser ditutup setiap job, RAM memang bisa turun lebih dekat ke cold state, tetapi job berikutnya akan membayar ulang biaya startup, login/session restore, dan warm-up browser.

Karena itu yang ditutup hanya `Page`. `Browser Context` tetap hidup agar cookies dan auth state tidak hilang. Ini memberi kompromi yang lebih sehat:

- job berikutnya tetap cepat karena Chromium dan context sudah warm;
- page lama dilepas sehingga DOM besar dari crawl sebelumnya tidak terus tertahan;
- session Instagram tidak logout dan tidak perlu login ulang.

## Cara Membaca RSS

RSS tinggi tidak otomatis berarti memory leak. Python, Chromium, glibc, ONNX, NumPy, dan library native lain bisa mempertahankan memory arena walau object Python sudah dilepas.

Yang dianggap sehat:

```text
48 MB cold
-> 300 MB first crawl peak
-> 150 MB post-job warm baseline
-> 300 MB next crawl peak
-> 150 MB post-job warm baseline
```

Yang mencurigakan:

```text
48 MB cold
-> 200 MB peak
-> 180 MB post-job
-> 350 MB peak
-> 330 MB post-job
-> 500 MB peak
-> 480 MB post-job
```

Fokus observasi ada di post-job baseline beberapa menit setelah crawl selesai, bukan hanya peak saat crawl berlangsung.

## Data Processing vs Preview

Worker response memisahkan data lengkap untuk processing dari data preview/debug:

- `processing_rows` hanya dikirim jika caller eksplisit meminta, misalnya pipeline persistence.
- `raw_rows` dan `source_raw_rows` adalah preview/debug rows yang dibatasi oleh `preview_row_limit`.

Ini mencegah response/result backend membawa seluruh hasil crawl besar saat caller hanya butuh preview, tanpa mengurangi data yang dipersist oleh pipeline.

## Content History Lookup

Worker tidak lagi menerima seluruh historical URL dari database. Flow baru:

1. Worker crawl sejumlah kandidat yang bounded.
2. API membaca URL kandidat dari hasil crawl.
3. API mengecek URL kandidat tersebut ke database secara batch.
4. Hanya URL yang belum ada yang diteruskan ke upsert sebagai new content.

Historical data tetap ada di database. Duplicate prevention tetap dipertahankan oleh pre-check bounded dan upsert idempotent.

## Observability

Log menggunakan marker `instagram_memory_state` pada:

- `JOB_START`
- `JOB_END`
- `PAGE_CLEANUP`

Field penting:

- `job_id`
- `worker_pid`
- `rss_mb`
- `child_rss_mb`
- `chromium_process_count`
- `has_browser`
- `has_context`
- `has_page`
- `crawled_content_count`
- `crawled_comment_count`
- `raw_rows_count`
- `processing_rows_count`

Jangan log cookies, credential, token, storage state, session id, atau body komentar.

## Checklist Setelah Deploy

Pantau minimal 5 sampai 10 job berurutan:

- RSS cold setelah restart.
- RSS setelah browser warm.
- RSS peak saat crawl.
- RSS tepat setelah `PAGE_CLEANUP`.
- RSS 1 sampai 5 menit setelah job selesai.
- Jumlah Chromium child process.
- Nilai `has_browser=true`, `has_context=true`, `has_page=false` setelah cleanup.
- `processing_rows_count` hanya muncul besar pada caller pipeline yang memang meminta data lengkap.
- `raw_rows_count` tidak melebihi `preview_row_limit`.

Kondisi sehat setelah job selesai:

```text
has_browser=true
has_context=true
has_page=false
chromium_process_count tetap stabil
post-job RSS baseline tidak naik monoton
```

## Kapan Perlu Investigasi Lanjutan?

Investigasi lagi jika salah satu terjadi:

- `has_page=true` setelah `PAGE_CLEANUP`.
- `chromium_process_count` bertambah setiap job.
- post-job RSS terus naik pada job dengan ukuran mirip.
- `raw_rows_count` melebihi `preview_row_limit`.
- pipeline kehilangan rows walau `processing_rows_count` benar.
- login/session hilang setelah page recreate.

Jika ini terjadi, langkah berikutnya bukan langsung restart container terjadwal, tetapi lihat apakah perlu recycle context periodik, cap crawl lebih ketat, atau cleanup resource Chromium tambahan.
