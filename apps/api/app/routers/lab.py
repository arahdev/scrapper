from app.features.lab import router as _impl
from app.features.lab.router import ACTIVE_JOB_CONFLICT_DETAIL, _ensure_lab_unlocked, router

job_store = _impl.job_store
