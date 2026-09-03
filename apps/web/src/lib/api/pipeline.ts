import { request, withPlatform } from "./client";
import type {
  ExtractionJobDetailList,
  PipelineActionPayload,
  PipelineCycleSummary,
  PipelineDispatchResponse,
  PipelineExecutionSummary,
  PipelineScheduleUpdatePayload,
  PipelineStatus,
  PlatformName,
  WorkerPoolSessionStatus,
} from "./types";

export function getPipelineStatus(platform: PlatformName) {
  return request<PipelineStatus>(withPlatform("/pipelines/instagram/status", platform));
}

export function getPipelineWorkerSessions(platform: PlatformName) {
  return request<{ items: WorkerPoolSessionStatus[] }>(
    withPlatform("/pipelines/instagram/workers", platform),
  );
}

export function getLatestExecution(platform: PlatformName) {
  return request<PipelineExecutionSummary | null>(
    withPlatform("/pipelines/instagram/executions/latest", platform),
  );
}

export function getRecentJobs(platform: PlatformName) {
  return request<{ items: PipelineExecutionSummary[] }>(
    withPlatform("/pipelines/instagram/executions", platform),
  );
}

export function getRecentCycleSummaries(platform: PlatformName) {
  return request<{ items: PipelineCycleSummary[] }>(
    withPlatform("/pipelines/instagram/executions/cycles", platform),
  );
}

export function getExecutionDetail(platform: PlatformName, jobId: string) {
  return request<PipelineExecutionSummary | null>(
    withPlatform(`/pipelines/instagram/executions/${jobId}`, platform),
  );
}

export function getExecutionJobs(
  platform: PlatformName,
  jobId: string,
  page = 1,
  pageSize = 10,
) {
  return request<ExtractionJobDetailList>(
    withPlatform(
      `/pipelines/instagram/executions/${jobId}/jobs?page=${page}&page_size=${pageSize}`,
      platform,
    ),
  );
}

export function runDiscoverOnce(payload: PipelineActionPayload) {
  return request<PipelineDispatchResponse>("/pipelines/instagram/run-discover-once", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function runFullPipelineOnce(payload: PipelineActionPayload) {
  return request<PipelineDispatchResponse>("/pipelines/instagram/run-full-pipeline-once", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function startAutoPipeline(payload: PipelineActionPayload) {
  return request<any>("/pipelines/instagram/auto/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function stopAutoPipeline(platform: PlatformName) {
  return request<any>(withPlatform("/pipelines/instagram/auto/stop", platform), {
    method: "POST",
  });
}

export function updateAutoPipelineSchedule(
  platform: PlatformName,
  payload: PipelineScheduleUpdatePayload,
) {
  return request<PipelineStatus>(withPlatform("/pipelines/instagram/auto/schedule", platform), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function retryJob(platform: PlatformName, jobId: string) {
  return request<any>(withPlatform(`/pipelines/instagram/jobs/${jobId}/retry`, platform), {
    method: "POST",
  });
}
