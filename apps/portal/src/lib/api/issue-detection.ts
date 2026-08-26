import { request } from "./client";
import type { IssueSort, PlatformName, SocialIssueDetail, SocialIssueListResponse } from "./types";

export function listSocialIssues(
  platform: PlatformName,
  limit = 60,
  sort: IssueSort = "recommended",
) {
  const params = new URLSearchParams({
    platform,
    limit: String(limit),
    sort,
  });
  return request<SocialIssueListResponse>(
    `/portal/issues?${params.toString()}`,
  );
}

export function getSocialIssueDetail(issueId: number, platform: PlatformName) {
  return request<SocialIssueDetail>(
    `/portal/issues/${issueId}?platform=${encodeURIComponent(platform)}`,
  );
}
