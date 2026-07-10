# Facade Cleanup Plan

Dokumen ini mencatat facade transisi di `apps/api/app/` yang masih punya referensi aktif dan batch penghapusan yang aman.

## Masih Aktif

Saat ini tidak ada facade transisi utama di `apps/api/app/` yang masih dipakai oleh test backend API.

Facade yang tersisa di area schema shared hanya:

- `app/schemas/extraction_fields.py`
- `app/schemas/platforms.py`
- `app/schemas/response.py`

Ketiganya bukan facade transisi domain lama, tetapi compatibility surface untuk primitive shared yang masih memang boleh tetap flat.

## Batch 1: Sudah Dihapus

Facade berikut nol referensi aktif di `apps/api` saat audit terakhir:

- `app/routers/accounts.py`
- `app/routers/auth.py`
- `app/routers/extraction_configs.py`
- `app/routers/jobs.py`
- `app/routers/pipelines.py`
- `app/routers/targets.py`
- `app/routers/users.py`
- `app/schemas/extraction_configs.py`
- `app/schemas/jobs.py`
- `app/services/auth/dependencies.py`
- `app/services/auth/service.py`

## Batch 2: Sudah Dihapus

- `app/routers/lab.py`
- `app/services/auth/admin_users.py`
- `app/services/auth/login_throttle.py`
- `app/services/auth/security.py`
- `app/services/job_executor.py`
- `app/services/pipeline_orchestrator.py`

## Batch 3: Sudah Dihapus

- `app/schemas/accounts.py`
- `app/schemas/auth.py`
- `app/schemas/pipelines.py`
- `app/schemas/targets.py`
- `app/schemas/users.py`

## Batch Berikutnya

1. Pertahankan `app/schemas/extraction_fields.py`, `platforms.py`, dan `response.py` sebagai shared compatibility surface kecuali ada keputusan arsitektur baru untuk menghapus flat entrypoint shared.
2. Jika ingin memperketat arsitektur, tambahkan audit CI sederhana agar import internal baru tidak kembali memakai facade yang sudah dihapus.
