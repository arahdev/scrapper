from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.schemas.jobs import ExtractionMode, JobResponse, ServiceName


class InMemoryJobStore:
    def __init__(self) -> None:
        self._jobs: list[JobResponse] = []

    def list(self) -> list[JobResponse]:
        return list(self._jobs)

    def create(
        self,
        *,
        service: ServiceName,
        target_url: str,
        extraction_mode: ExtractionMode,
    ) -> JobResponse:
        job = JobResponse(
            job_id=uuid4(),
            service=service,
            status="queued",
            target_url=target_url,
            extraction_mode=extraction_mode,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._jobs.insert(0, job)
        return job

    def get(self, job_id: UUID) -> JobResponse | None:
        for job in self._jobs:
            if job.job_id == job_id:
                return job
        return None

    def update(self, job_id: UUID, **changes: object) -> JobResponse:
        job = self.get(job_id)
        if job is None:
            raise KeyError(f"Job {job_id} not found")

        for field_name, value in changes.items():
            setattr(job, field_name, value)
        job.updated_at = datetime.now(UTC)
        return job


job_store = InMemoryJobStore()
