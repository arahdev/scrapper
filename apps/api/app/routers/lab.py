"""Compatibility facade for the lab feature router."""

from fastapi import HTTPException

from app.features.lab import service as _service
from app.features.lab.router import ACTIVE_JOB_CONFLICT_DETAIL, router

job_store = _service.job_store


def _ensure_lab_unlocked(platform: str = "instagram") -> None:
    try:
        _service.ensure_lab_unlocked(platform)
    except _service.LabConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
