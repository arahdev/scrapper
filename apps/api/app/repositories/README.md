# Repositories Folder

Folder `app/repositories/` adalah rumah untuk persistence level rendah:

- raw SQL
- akses `db_connection()`
- mapping hasil query ke shape Python sederhana
- update/insert/select yang langsung menyentuh tabel

Folder ini sengaja dipisah dari `app/features/` karena boundary keduanya berbeda.

## Kenapa Tidak Digabung ke `app/features`

`app/features/<domain>/` adalah boundary domain dan use-case. Di sana kita menaruh:

- router HTTP
- schema request/response
- service/business logic
- repository facade atau domain barrel bila perlu

Sedangkan `app/repositories/` fokus pada detail persistence yang bisa dipakai ulang lintas feature. Contohnya:

- `content_repository.py` dipakai flow pipeline, jobs, dan scheduling
- `platform_repository.py` atau `auth_repository.py` menyimpan detail query yang tidak perlu bocor ke layer domain

Kalau semua SQL dipindah ke masing-masing `app/features/<domain>/repository.py`, risikonya:

- query serupa tersebar ke banyak feature
- logic domain dan detail SQL jadi bercampur
- reuse lintas feature makin sulit
- migrasi/modularisasi backend jadi lebih berisik karena setiap feature harus memegang detail DB sendiri

## Hubungan Dengan `app/features/<domain>/repository.py`

Pada struktur backend sekarang:

- `app/repositories/*.py` = source of truth untuk SQL/raw persistence
- `app/features/<domain>/repository.py` = facade tipis atau domain barrel ke repository shared yang relevan

Artinya, untuk kode internal baru:

- jika yang ditambah adalah query SQL baru, tempat utamanya di `app/repositories/`
- jika feature butuh entry point domain yang rapi, `app/features/<domain>/repository.py` boleh me-reexport atau membungkus tipis repository shared

## Rule Singkat

- Jangan taruh raw SQL baru di `app/services/`
- Jangan campur business rule dengan SQL dalam satu module
- Utamakan `app/features/*` untuk orchestration domain
- Utamakan `app/repositories/*` untuk detail baca/tulis database

Pemisahan ini menjaga feature tetap mudah dibaca, sambil mempertahankan satu tempat yang konsisten untuk persistence layer.
