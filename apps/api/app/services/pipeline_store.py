from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.schemas.pipelines import (
    PipelineActionRequest,
    PipelineExecutionSummary,
    PipelineStatusResponse,
)
from app.schemas.platforms import PlatformName


class InMemoryPipelineStore:
    def __init__(self) -> None:
        self._status_by_platform: dict[PlatformName, PipelineStatusResponse] = {}
        self._executions_by_platform: dict[PlatformName, list[PipelineExecutionSummary]] = {}
        self._retry_payloads: dict[UUID, tuple[str, PipelineActionRequest]] = {}

    def get_status(self, platform: PlatformName) -> PipelineStatusResponse:
        return self._status_by_platform.get(
            platform,
            PipelineStatusResponse(
                mode="stopped",
                interval_label="every 3 hours",
                message="Auto Pipeline belum dijalankan.",
            ),
        )

    def set_status(self, platform: PlatformName, status: PipelineStatusResponse) -> PipelineStatusResponse:
        self._status_by_platform[platform] = status
        return status

    def mark_manual_activity(self, platform: PlatformName, message: str | None = None) -> PipelineStatusResponse:
        current = self.get_status(platform)
        next_status = current.model_copy(
            update={
                "mode": "manual",
                "message": message or current.message,
            }
        )
        self._status_by_platform[platform] = next_status
        return next_status

    def start_auto(self, platform: PlatformName, message: str | None = None) -> PipelineStatusResponse:
        now = datetime.now(UTC)
        status = PipelineStatusResponse(
            mode="auto_running",
            started_at=now,
            last_scheduled_run_at=None,
            next_scheduled_run_at=now + timedelta(hours=3),
            interval_label="every 3 hours",
            message=message or "Auto Pipeline aktif.",
        )
        self._status_by_platform[platform] = status
        return status

    def stop_auto(self, platform: PlatformName, message: str | None = None) -> PipelineStatusResponse:
        current = self.get_status(platform)
        status = current.model_copy(
            update={
                "mode": "stopped",
                "next_scheduled_run_at": None,
                "message": message or "Auto Pipeline dihentikan.",
            }
        )
        self._status_by_platform[platform] = status
        return status

    def mark_error(self, platform: PlatformName, message: str) -> PipelineStatusResponse:
        current = self.get_status(platform)
        status = current.model_copy(update={"mode": "error", "message": message})
        self._status_by_platform[platform] = status
        return status

    def record_execution(
        self,
        platform: PlatformName,
        execution: PipelineExecutionSummary,
        *,
        retry_kind: str,
        retry_payload: PipelineActionRequest,
    ) -> PipelineExecutionSummary:
        bucket = self._executions_by_platform.setdefault(platform, [])
        bucket.insert(0, execution)
        self._retry_payloads[execution.job_id] = (retry_kind, retry_payload)
        return execution

    def list_executions(self, platform: PlatformName) -> list[PipelineExecutionSummary]:
        return list(self._executions_by_platform.get(platform, []))

    def latest_execution(self, platform: PlatformName) -> PipelineExecutionSummary | None:
        executions = self._executions_by_platform.get(platform, [])
        return executions[0] if executions else None

    def get_retry_request(self, job_id: UUID) -> tuple[str, PipelineActionRequest] | None:
        return self._retry_payloads.get(job_id)


pipeline_store = InMemoryPipelineStore()
