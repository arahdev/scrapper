import { request } from "./client";
import type { PlatformName, SocialIssueDetail, SocialIssueListResponse } from "./types";

export function listSocialIssues(platform: PlatformName, limit = 60) {
  return request<SocialIssueListResponse>(
    `/portal/issues?platform=${encodeURIComponent(platform)}&limit=${limit}`,
  );
}

export function getSocialIssueDetail(issueId: number, platform: PlatformName) {
  return request<SocialIssueDetail>(
    `/portal/issues/${issueId}?platform=${encodeURIComponent(platform)}`,
  );
}
