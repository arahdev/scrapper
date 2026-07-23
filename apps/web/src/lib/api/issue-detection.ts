import { request } from "./client";
import type {
  IssueDetectionJobsResponse,
  IssueDetectionRunPayload,
  IssueDetectionRunResponse,
  IssueDetectionStatus,
  IssueDetectionStep,
  PlatformName,
} from "./types";

export function runIssueDetectionStep(
  step: IssueDetectionStep,
  payload: IssueDetectionRunPayload,
) {
  return request<IssueDetectionRunResponse>(`/issue-detection/${step}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getIssueDetectionJobs(platform: PlatformName, limit = 20) {
  return request<IssueDetectionJobsResponse>(
    `/issue-detection/jobs?platform=${encodeURIComponent(platform)}&limit=${limit}`,
  );
}

export function getIssueDetectionStatus(platform: PlatformName) {
  return request<IssueDetectionStatus>(
    `/issue-detection/status?platform=${encodeURIComponent(platform)}`,
  );
}
