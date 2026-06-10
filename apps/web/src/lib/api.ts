const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
export type ExtractionMode = "generic" | "instagram_profile_posts";
export type InstagramAccountStatus =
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

export type InstagramAccount = {
  id: string;
  account_key: string;
  label: string;
  username: string | null;
  storage_state_path: string;
  session_status: InstagramAccountStatus;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
};

export type InstagramTargetAccount = {
  id: string;
  label: string;
  username: string;
  target_url: string;
  created_at: string;
  updated_at: string;
};

export type InstagramExtractionConfigColumn = {
  source_path: string;
  label: string;
};

export type InstagramExtractionConfig = {
  id: string;
  name: string;
  extraction_mode: ExtractionMode;
  candidate_selector: string;
  next_button_selector: string | null;
  columns: InstagramExtractionConfigColumn[];
  created_at: string;
  updated_at: string;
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

export function fetchHealth() {
  return request<{ status: string; environment: string }>("/health");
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

export function createInstagramJob(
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
      service: "instagram",
      target_url: targetUrl,
      extraction_mode: extractionMode,
    }),
  });
}

export function getInstagramLabStatus() {
  return request<{
    has_page: boolean;
    url: string;
    title: string;
    candidate_count: number;
    active_index: number;
    next_button_selector: string;
    session_state_available: boolean;
    extraction_mode: ExtractionMode;
  }>("/lab/instagram/status");
}

export function listInstagramAccounts() {
  return request<{ items: InstagramAccount[] }>("/instagram-accounts");
}

export function listInstagramTargetAccounts() {
  return request<{ items: InstagramTargetAccount[] }>("/instagram-target-accounts");
}

export function listInstagramExtractionConfigs() {
  return request<{ items: InstagramExtractionConfig[] }>("/instagram-extraction-configs");
}

export function createInstagramExtractionConfig(payload: {
  name: string;
  extraction_mode: ExtractionMode;
  candidate_selector: string;
  next_button_selector?: string | null;
  columns: InstagramExtractionConfigColumn[];
}) {
  return request<InstagramExtractionConfig>("/instagram-extraction-configs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteInstagramExtractionConfig(configId: string) {
  return request<{ deleted: boolean }>(`/instagram-extraction-configs/${configId}`, {
    method: "DELETE",
  });
}

export function createInstagramTargetAccount(label: string, username: string) {
  return request<InstagramTargetAccount>("/instagram-target-accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ label, username }),
  });
}

export function deleteInstagramTargetAccount(targetAccountId: string) {
  return request<{ deleted: boolean }>(`/instagram-target-accounts/${targetAccountId}`, {
    method: "DELETE",
  });
}

export function createInstagramAccount(label: string, username?: string) {
  return request<InstagramAccount>("/instagram-accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      label,
      username: username?.trim() || null,
    }),
  });
}

export function deleteInstagramAccount(accountId: string) {
  return request<{ deleted: boolean }>(`/instagram-accounts/${accountId}`, {
    method: "DELETE",
  });
}

export function selectInstagramAccount(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/select`, {
    method: "POST",
  });
}

export function startInstagramLogin(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/auth/login/start`, {
    method: "POST",
  });
}

export function getInstagramLoginStatus(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/auth/login/status`);
}

export function saveInstagramLoginSession(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/auth/login/save`, {
    method: "POST",
  });
}

export function cancelInstagramLogin(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/auth/login/cancel`, {
    method: "POST",
  });
}

export function checkInstagramSavedSession(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/auth/session/check`);
}

export function logoutInstagramSession(accountId: string) {
  return request<any>(`/instagram-accounts/${accountId}/auth/logout`, {
    method: "POST",
  });
}

export function instagramLabOpen(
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
      account_id: accountId,
      extraction_config_id: extractionConfigId || null,
      url: targetUrl,
      headless,
      extraction_mode: extractionMode,
    }),
  });
}

export function instagramLabRefresh() {
  return request<any>("/lab/instagram/refresh", {
    method: "POST",
  });
}

export function switchInstagramCandidate(direction: "next-table" | "prev-table") {
  return request<any>(`/lab/instagram/${direction}`, {
    method: "POST",
  });
}

export function findInstagramNextButtons() {
  return request<any>("/lab/instagram/find-next-buttons", {
    method: "POST",
  });
}

export function setInstagramNextButton(selector: string) {
  return request<any>("/lab/instagram/set-next-button", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ selector }),
  });
}

export function instagramLabClickNext() {
  return request<any>("/lab/instagram/click-next", {
    method: "POST",
  });
}

export function instagramLabScrollOnce(minDelay: number, maxDelay: number) {
  return request<any>("/lab/instagram/scroll-once", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      min_delay: minDelay,
      max_delay: maxDelay,
    }),
  });
}

export function instagramLabClose() {
  return request<any>("/lab/instagram/close", {
    method: "POST",
  });
}

export function setInstagramExtractionMode(extractionMode: ExtractionMode) {
  return request<any>("/lab/instagram/set-extraction-mode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ extraction_mode: extractionMode }),
  });
}
