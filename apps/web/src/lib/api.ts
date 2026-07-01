const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
export type ExtractionMode =
  | "generic"
  | "instagram_profile_posts"
  | "instagram_post_captions";
export type PlatformName = string;
export type SocialPlatform = {
  name: string;
  display_name: string;
  base_url: string;
  worker_url: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};
export type SocialAccountStatus =
  | "SESSION_NOT_FOUND"
  | "NEED_RELOGIN"
  | "CHALLENGE_REQUIRED"
  | "NETWORK_TIMEOUT"
  | "UNKNOWN_ERROR"
  | "VALID"
  | "LOGIN_PENDING"
  | "LOGIN_SESSION_SAVED"
  | "CANCELLED"
  | "LOGGED_OUT"
  | "IDLE";

export type SocialAccount = {
  id: string;
  platform: PlatformName;
  account_key: string;
  label: string;
  username: string | null;
  storage_state_path: string;
  session_status: SocialAccountStatus;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SocialTargetAccount = {
  id: string;
  platform: PlatformName;
  label: string;
  username: string;
  target_url: string;
  created_at: string;
  updated_at: string;
};

export type ExtractionConfigColumn = {
  source_path: string;
  label: string;
};

export type ExtractionConfig = {
  id: string;
  platform: PlatformName;
  name: string;
  extraction_mode: ExtractionMode;
  candidate_selector: string;
  next_button_selector: string | null;
  columns: ExtractionConfigColumn[];
  created_at: string;
  updated_at: string;
};

export type ExtractionFieldOption = {
  table: "social_contents" | "social_comments";
  column: string;
  label: string;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) {
        detail = payload.detail;
      }
    } catch {
      // Ignore non-JSON error bodies.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

function withPlatform(path: string, platform: PlatformName) {
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}platform=${encodeURIComponent(platform)}`;
}

export function fetchHealth() {
  return request<{ status: string; environment: string }>("/health");
}

export function listSocialPlatforms(activeOnly = true) {
  return request<{ items: SocialPlatform[] }>(
    `/social-platforms?active_only=${activeOnly ? "true" : "false"}`,
  );
}

export function fetchJobs() {
  return request<{
    items: Array<{
      job_id: string;
      service: string;
      status: string;
      target_url: string;
      extraction_mode: ExtractionMode;
      created_at: string;
      updated_at: string | null;
      error: string | null;
      result: {
        title?: string;
        candidate_count?: number;
        extracted_row_count?: number;
      } | null;
    }>;
  }>("/jobs");
}

export function createPlatformJob(
  platform: PlatformName,
  accountId: string,
  targetUrl: string,
  extractionMode: ExtractionMode,
  extractionConfigId?: string,
) {
  return request<{
    job: {
      job_id: string;
      service: string;
      status: string;
      target_url: string;
      extraction_mode: ExtractionMode;
      created_at: string;
      updated_at: string | null;
      error: string | null;
      result: {
        title?: string;
        candidate_count?: number;
        extracted_row_count?: number;
      } | null;
    };
  }>("/jobs", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      account_id: accountId,
      extraction_config_id: extractionConfigId || null,
      service: platform,
      target_url: targetUrl,
      extraction_mode: extractionMode,
    }),
  });
}

export function getPlatformLabStatus(platform: PlatformName) {
  return request<{
    has_browser: boolean;
    has_context: boolean;
    has_page: boolean;
    url: string;
    title: string;
    candidate_count: number;
    active_index: number;
    next_button_selector: string;
    session_state_available: boolean;
    extraction_mode: ExtractionMode;
    has_extraction_profile: boolean;
    storage_state_path: string;
    headless: boolean;
  }>(withPlatform("/lab/instagram/status", platform));
}

export function listPlatformAccounts(platform: PlatformName) {
  return request<{ items: SocialAccount[] }>(withPlatform("/social-accounts", platform));
}

export function listPlatformTargetAccounts(platform: PlatformName) {
  return request<{ items: SocialTargetAccount[] }>(
    withPlatform("/social-target-accounts", platform),
  );
}

export function listExtractionConfigs(platform: PlatformName) {
  return request<{ items: ExtractionConfig[] }>(
    withPlatform("/social-extraction-configs", platform),
  );
}

export function listExtractionFieldOptions(platform: PlatformName) {
  return request<{ items: ExtractionFieldOption[] }>(
    withPlatform("/social-extraction-configs/field-options", platform),
  );
}

export function createExtractionConfig(payload: {
  platform: PlatformName;
  name: string;
  extraction_mode: ExtractionMode;
  candidate_selector: string;
  next_button_selector?: string | null;
  columns: ExtractionConfigColumn[];
}) {
  return request<ExtractionConfig>("/social-extraction-configs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateExtractionConfig(
  configId: string,
  payload: {
    platform: PlatformName;
    name: string;
    extraction_mode: ExtractionMode;
    candidate_selector: string;
    next_button_selector?: string | null;
    columns: ExtractionConfigColumn[];
  },
) {
  return request<ExtractionConfig>(`/social-extraction-configs/${configId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteExtractionConfig(platform: PlatformName, configId: string) {
  return request<{ deleted: boolean }>(withPlatform(`/social-extraction-configs/${configId}`, platform), {
    method: "DELETE",
  });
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
  targetAccountId: string,
) {
  return request<{ deleted: boolean }>(
    withPlatform(`/social-target-accounts/${targetAccountId}`, platform),
    {
    method: "DELETE",
    },
  );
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
  return request<{ deleted: boolean }>(withPlatform(`/social-accounts/${accountId}`, platform), {
    method: "DELETE",
  });
}

export function selectPlatformAccount(platform: PlatformName, accountId: string) {
  return request<any>(withPlatform(`/social-accounts/${accountId}/select`, platform), {
    method: "POST",
  });
}

export function startPlatformLogin(platform: PlatformName, accountId: string) {
  return request<any>(withPlatform(`/social-accounts/${accountId}/auth/login/start`, platform), {
    method: "POST",
  });
}

export function getPlatformLoginStatus(platform: PlatformName, accountId: string) {
  return request<any>(withPlatform(`/social-accounts/${accountId}/auth/login/status`, platform));
}

export function savePlatformLoginSession(accountId: string) {
  return request<any>(`/social-accounts/${accountId}/auth/login/save`, {
    method: "POST",
  });
}

export function cancelPlatformLogin(platform: PlatformName, accountId: string) {
  return request<any>(withPlatform(`/social-accounts/${accountId}/auth/login/cancel`, platform), {
    method: "POST",
  });
}

export function checkPlatformSavedSession(accountId: string) {
  return request<any>(`/social-accounts/${accountId}/auth/session/check`);
}

export function logoutPlatformSession(platform: PlatformName, accountId: string) {
  return request<any>(withPlatform(`/social-accounts/${accountId}/auth/logout`, platform), {
    method: "POST",
  });
}

export function openPlatformLab(
  platform: PlatformName,
  accountId: string,
  targetUrl: string,
  headless: boolean,
  extractionMode: ExtractionMode,
  extractionConfigId?: string,
) {
  return request<any>("/lab/instagram/open", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      account_id: accountId,
      extraction_config_id: extractionConfigId || null,
      url: targetUrl,
      headless,
      extraction_mode: extractionMode,
    }),
  });
}

export function startPlatformLabBrowser(
  platform: PlatformName,
  accountId: string,
  headless: boolean,
) {
  return request<any>("/lab/instagram/browser/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      account_id: accountId,
      headless,
    }),
  });
}

export function restartPlatformLabBrowser(
  platform: PlatformName,
  accountId: string,
  headless: boolean,
) {
  return request<any>("/lab/instagram/browser/restart", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      account_id: accountId,
      headless,
    }),
  });
}

export function stopPlatformLabBrowser(platform: PlatformName) {
  return request<any>(withPlatform("/lab/instagram/browser/stop", platform), {
    method: "POST",
  });
}

export function refreshPlatformLab(platform: PlatformName) {
  return request<any>(withPlatform("/lab/instagram/refresh", platform), {
    method: "POST",
  });
}

export function switchPlatformCandidate(
  platform: PlatformName,
  direction: "next-table" | "prev-table",
) {
  return request<any>(withPlatform(`/lab/instagram/${direction}`, platform), {
    method: "POST",
  });
}

export function findPlatformNextButtons(platform: PlatformName) {
  return request<any>(withPlatform("/lab/instagram/find-next-buttons", platform), {
    method: "POST",
  });
}

export function setPlatformNextButton(platform: PlatformName, selector: string) {
  return request<any>("/lab/instagram/set-next-button", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ platform, selector }),
  });
}

export function clickPlatformNext(platform: PlatformName) {
  return request<any>(withPlatform("/lab/instagram/click-next", platform), {
    method: "POST",
  });
}

export function scrollPlatformLabOnce(platform: PlatformName, minDelay: number, maxDelay: number) {
  return request<any>("/lab/instagram/scroll-once", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      min_delay: minDelay,
      max_delay: maxDelay,
    }),
  });
}

export function closePlatformLab(platform: PlatformName) {
  return request<any>(withPlatform("/lab/instagram/close", platform), {
    method: "POST",
  });
}

export function setPlatformExtractionMode(platform: PlatformName, extractionMode: ExtractionMode) {
  return request<any>("/lab/instagram/set-extraction-mode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ platform, extraction_mode: extractionMode }),
  });
}

export function setPlatformExtractionProfile(
  platform: PlatformName,
  extractionConfigId?: string,
) {
  return request<any>("/lab/instagram/set-extraction-profile", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      extraction_config_id: extractionConfigId || null,
    }),
  });
}
