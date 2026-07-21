from __future__ import annotations

from app.celery_app import celery_app
from app.features.content_enrichment.schemas import ContentEnrichmentRunRequest
from app.features.content_enrichment.service import run_content_enrichment


def enqueue_content_enrichment(payload: ContentEnrichmentRunRequest) -> str:
    task = run_content_enrichment_task.delay(payload.model_dump(mode="json"))
    return str(task.id)


@celery_app.task(name="app.tasks.content_enrichment.run_content_enrichment")
def run_content_enrichment_task(
    payload: dict[str, object],
) -> dict[str, object]:
    request_payload = ContentEnrichmentRunRequest.model_validate(payload)
    result = run_content_enrichment(request_payload)
    return result.model_dump(mode="json")
