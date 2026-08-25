import { request } from "./client";
import type { PlatformName, SocialIssueDetail, SocialIssueListResponse } from "./types";

export function listSocialIssues(platform: PlatformName, limit = 60) {
  return request<SocialIssueListResponse>(
    `/issue-detection/issues?platform=${encodeURIComponent(platform)}&limit=${limit}`,
  );
}

export function getSocialIssueDetail(issueId: number, platform: PlatformName) {
  return request<SocialIssueDetail>(
    `/issue-detection/issues/${issueId}?platform=${encodeURIComponent(platform)}`,
  );
}
