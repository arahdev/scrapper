import { request, withPlatform } from "./client";
import type {
  PlatformName,
  SocialAccount,
  SocialAccountSessionImportPayload,
} from "./types";

export function listPlatformAccounts(platform: PlatformName) {
  return request<{ items: SocialAccount[] }>(withPlatform("/social-accounts", platform));
}

export function createPlatformAccount(
  platform: PlatformName,
  label: string,
  username?: string,
) {
  return request<SocialAccount>("/social-accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      label,
      username: username?.trim() || null,
    }),
  });
}

export function deletePlatformAccount(platform: PlatformName, accountId: string) {
  return request<{ deleted: boolean }>(
    withPlatform(`/social-accounts/${accountId}`, platform),
    {
      method: "DELETE",
    },
  );
}

export function selectPlatformAccount(platform: PlatformName, accountId: string) {
  return request<any>(withPlatform(`/social-accounts/${accountId}/select`, platform), {
    method: "POST",
  });
}

export function startPlatformLogin(platform: PlatformName, accountId: string) {
  return request<any>(
    withPlatform(`/social-accounts/${accountId}/auth/login/start`, platform),
    {
      method: "POST",
    },
  );
}

export function getPlatformLoginStatus(platform: PlatformName, accountId: string) {
  return request<any>(
    withPlatform(`/social-accounts/${accountId}/auth/login/status`, platform),
  );
}

export function savePlatformLoginSession(accountId: string) {
  return request<any>(`/social-accounts/${accountId}/auth/login/save`, {
    method: "POST",
  });
}

export function cancelPlatformLogin(platform: PlatformName, accountId: string) {
  return request<any>(
    withPlatform(`/social-accounts/${accountId}/auth/login/cancel`, platform),
    {
      method: "POST",
    },
  );
}

export function checkPlatformSavedSession(accountId: string) {
  return request<any>(`/social-accounts/${accountId}/auth/session/check`);
}

export function importPlatformSession(
  platform: PlatformName,
  accountId: string,
  payload: SocialAccountSessionImportPayload,
) {
  return request<any>(
    withPlatform(`/social-accounts/${accountId}/auth/session/import`, platform),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export function logoutPlatformSession(platform: PlatformName, accountId: string) {
  return request<any>(
    withPlatform(`/social-accounts/${accountId}/auth/logout`, platform),
    {
      method: "POST",
    },
  );
}
