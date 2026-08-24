import { request, withPlatform } from "./client";
import type {
  ExtractionConfig,
  SocialAccount,
  SocialTargetCommentsCrawlMode,
  PlatformName,
  SocialTargetAccount,
  SocialTargetGeoContext,
  SocialTargetAccountProfileSyncResponse,
  SocialTargetAccountType,
} from "./types";

export function listPlatformTargetAccounts(
  platform: PlatformName,
  options?: { includeInactive?: boolean },
) {
  const includeInactive = options?.includeInactive ? "&include_inactive=true" : "";
  return request<{ items: SocialTargetAccount[] }>(
    `${withPlatform("/social-target-accounts", platform)}${includeInactive}`,
  );
}

export function createPlatformTargetAccount(
  platform: PlatformName,
  label: string,
  username: string,
  accountType: SocialTargetAccountType,
  commentsEnabled = true,
  commentsCrawlMode: SocialTargetCommentsCrawlMode = "MIN_COMMENT_COUNT",
  commentsMinCount: number | null = 500,
  geoContext: SocialTargetGeoContext | null = null,
) {
  return request<SocialTargetAccount>("/social-target-accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      label,
      username,
      account_type: accountType,
      geo_context: geoContext,
      comments_enabled: commentsEnabled,
      comments_crawl_mode: commentsCrawlMode,
      comments_min_count: commentsCrawlMode === "MIN_COMMENT_COUNT" ? commentsMinCount : null,
    }),
  });
}

export function deletePlatformTargetAccount(
  platform: PlatformName,
  targetAccountId: number,
) {
  return request<{ deleted: boolean }>(
    withPlatform(`/social-target-accounts/${targetAccountId}`, platform),
    {
      method: "DELETE",
    },
  );
}

export function updatePlatformTargetAccount(
  platform: PlatformName,
  targetAccountId: number,
  payload: {
    label?: string;
    username?: string;
    is_active?: boolean;
    comments_enabled?: boolean;
    comments_crawl_mode?: SocialTargetCommentsCrawlMode;
    comments_min_count?: number | null;
    account_type?: SocialTargetAccountType;
    geo_context?: SocialTargetGeoContext | null;
  },
) {
  return request<SocialTargetAccount>(
    withPlatform(`/social-target-accounts/${targetAccountId}`, platform),
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export function syncPlatformTargetAccountProfiles(
  platform: PlatformName,
  payload: {
    account_id: SocialAccount["id"];
    extraction_config_id: ExtractionConfig["id"];
    target_account_ids: number[];
  },
) {
  return request<SocialTargetAccountProfileSyncResponse>("/social-target-accounts/sync-profile", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      account_id: payload.account_id,
      extraction_config_id: payload.extraction_config_id,
      target_account_ids: payload.target_account_ids,
    }),
  });
}
