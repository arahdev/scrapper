from __future__ import annotations

from celery import Celery
from kombu import Queue

from app.config import settings


celery_app = Celery(
    "analytics_api",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.pipeline",
        "app.tasks.content_enrichment",
        "app.tasks.issue_detection",
        "app.tasks.comment_enrichment",
        "app.tasks.geo_normalization",
        "app.tasks.portal_audit",
    ],
)

celery_app.conf.update(
    task_default_queue=settings.celery_queue_name,
    task_queues=(Queue(settings.celery_queue_name),),
    task_routes={
        "app.tasks.pipeline.*": {"queue": settings.celery_queue_name},
        "app.tasks.content_enrichment.*": {"queue": settings.celery_queue_name},
        "app.tasks.issue_detection.*": {"queue": settings.celery_queue_name},
        "app.tasks.comment_enrichment.*": {"queue": settings.celery_queue_name},
        "app.tasks.geo_normalization.*": {"queue": settings.celery_queue_name},
        "app.tasks.portal_audit.*": {"queue": settings.celery_queue_name},
    },
    broker_transport_options={
        "global_keyprefix": f"{settings.redis_key_prefix}broker:",
    },
    result_backend_transport_options={
        "global_keyprefix": f"{settings.redis_key_prefix}result:",
    },
    beat_schedule={
        "dispatch-due-auto-pipelines": {
            "task": "app.tasks.pipeline.dispatch_due_auto_pipelines",
            "schedule": float(settings.pipeline_scheduler_poll_seconds),
        },
        "cleanup-portal-audit-logs": {
            "task": "app.tasks.portal_audit.cleanup_old_portal_audit_records",
            "schedule": 86400.0,
        }
    },
    beat_schedule_filename="/tmp/celerybeat-schedule-scraping-data",
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    timezone=settings.celery_timezone,
    enable_utc=True,
)
