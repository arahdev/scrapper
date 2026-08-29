import { request } from "./client";
import type {
  IssueClusterGeneratePayload,
  IssueDetectionJobsResponse,
  IssueMergeHistoryResponse,
  PendingClusterPreviewDetail,
  PendingClusterPreview,
  IssueDetectionRunPayload,
  IssueDetectionRunResponse,
  SocialIssueDeleteResponse,
  SocialIssueDetail,
  SocialIssueListResponse,
  IssueDetectionStatus,
  IssueDetectionStep,
  IssueSort,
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

export function runIssueMergeBackfill(payload: IssueDetectionRunPayload) {
  return request<IssueDetectionRunResponse>("/issue-detection/merge-backfill", {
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

export function getIssueMergeHistory(platform: PlatformName, limit = 50) {
  return request<IssueMergeHistoryResponse>(
    `/issue-detection/merge-history?platform=${encodeURIComponent(platform)}&limit=${limit}`,
  );
}

export function getIssueDetectionStatus(platform: PlatformName) {
  return request<IssueDetectionStatus>(
    `/issue-detection/status?platform=${encodeURIComponent(platform)}`,
  );
}

export function listSocialIssues(
  platform: PlatformName,
  limit = 100,
  sort: IssueSort = "recommended",
  includeHistory = true,
  search?: string,
) {
  const params = new URLSearchParams({
    platform,
    limit: String(limit),
    sort,
    include_history: String(includeHistory),
  });
  if (search?.trim()) {
    params.set("search", search.trim());
  }
  return request<SocialIssueListResponse>(
    `/issue-detection/issues?${params.toString()}`,
  );
}

export function getSocialIssueDetail(issueId: number, platform: PlatformName) {
  return request<SocialIssueDetail>(
    `/issue-detection/issues/${issueId}?platform=${encodeURIComponent(platform)}`,
  );
}

export function deleteSocialIssue(issueId: number, platform: PlatformName) {
  return request<SocialIssueDeleteResponse>(
    `/issue-detection/issues/${issueId}?platform=${encodeURIComponent(platform)}`,
    {
      method: "DELETE",
    },
  );
}

export function getPendingClusterPreview(platform: PlatformName, limit = 40) {
  return request<PendingClusterPreview>(
    `/issue-detection/clusters/preview?platform=${encodeURIComponent(platform)}&limit=${limit}`,
  );
}

export function getPendingClusterPreviewDetail(clusterId: string, platform: PlatformName) {
  return request<PendingClusterPreviewDetail>(
    `/issue-detection/clusters/preview/${encodeURIComponent(clusterId)}?platform=${encodeURIComponent(platform)}`,
  );
}

export function generatePreviewClusterIssues(payload: IssueClusterGeneratePayload) {
  return request<IssueDetectionRunResponse>("/issue-detection/clusters/preview/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
