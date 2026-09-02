from __future__ import annotations

from app.celery_app import celery_app
from app.features.portal.audit.service import cleanup_old_portal_audit_records


@celery_app.task(name="app.tasks.portal_audit.cleanup_old_portal_audit_records")
def cleanup_old_portal_audit_records_task() -> dict[str, int]:
    return cleanup_old_portal_audit_records()
