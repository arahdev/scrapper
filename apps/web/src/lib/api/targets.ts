import { request, withPlatform } from "./client";
import type { PlatformName, SocialTargetAccount } from "./types";

export function listPlatformTargetAccounts(platform: PlatformName) {
  return request<{ items: SocialTargetAccount[] }>(
    withPlatform("/social-target-accounts", platform),
  );
}

export function createPlatformTargetAccount(
  platform: PlatformName,
  label: string,
  username: string,
) {
  return request<SocialTargetAccount>("/social-target-accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ platform, label, username }),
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

export function updatePlatformTargetAccountCommentsEnabled(
  platform: PlatformName,
  targetAccountId: number,
  commentsEnabled: boolean,
) {
  return request<SocialTargetAccount>(
    withPlatform(`/social-target-accounts/${targetAccountId}`, platform),
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comments_enabled: commentsEnabled }),
    },
  );
}
