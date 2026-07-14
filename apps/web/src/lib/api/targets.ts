import { request, withPlatform } from "./client";
import type {
  ExtractionConfig,
  SocialAccount,
  PlatformName,
  SocialTargetAccount,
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
) {
  return request<SocialTargetAccount>("/social-target-accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ platform, label, username, account_type: accountType }),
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
    account_type?: SocialTargetAccountType;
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
