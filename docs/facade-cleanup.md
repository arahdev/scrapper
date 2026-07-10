# Facade Cleanup Plan

Dokumen ini mencatat facade transisi di `apps/api/app/` yang masih punya referensi aktif dan batch penghapusan yang aman.

## Masih Aktif

Facade berikut masih punya referensi aktif saat audit terakhir, jadi belum aman dihapus:

- `app/routers/lab.py`
  - dipakai test contract untuk `ACTIVE_JOB_CONFLICT_DETAIL`, `_ensure_lab_unlocked`, dan patch `job_store`
- `app/schemas/accounts.py`
  - dipakai test contract
- `app/schemas/auth.py`
  - dipakai test contract dan `user_repository.py`
- `app/schemas/pipelines.py`
  - dipakai test contract
- `app/schemas/targets.py`
  - dipakai test contract
- `app/schemas/users.py`
  - dipakai test contract
- `app/services/auth/admin_users.py`
  - dipakai test contract dan patch path lama
- `app/services/auth/login_throttle.py`
  - dipakai test contract dan patch path lama
- `app/services/auth/security.py`
  - dipakai `from app.services.auth import security` pada test auth security
- `app/services/job_executor.py`
  - masih dipakai `app/services/pipeline/execution.py`
- `app/services/pipeline_orchestrator.py`
  - dipakai test contract dan `features/pipeline/service.py`

## Batch 1: Aman Dihapus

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

## Batch Berikutnya

Setelah batch 1:

1. Pindahkan referensi test lama untuk `security`, `admin_users`, `login_throttle`, `pipeline_orchestrator`, dan `lab` ke path `app.features.*` bila memang ingin menghapus facade tersebut.
2. Setelah semua referensi internal dan test berpindah, hapus facade yang tersisa.
