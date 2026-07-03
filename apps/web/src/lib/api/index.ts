import { request, withPlatform } from "./client";
import { normalizeExtractionConfig, normalizeExtractionMode } from "./normalizers";
import type {
  ExtractionConfig,
  ExtractionConfigColumn,
  ExtractionFieldOption,
  ExtractionMode,
  PipelineActionPayload,
  PipelineExecutionSummary,
  PipelineStatus,
  PlatformName,
  SocialAccount,
  SocialPlatform,
  SocialTargetAccount,
} from "./types";

export type * from "./types";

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
  }>("/jobs").then((payload) => ({
    items: payload.items.map((item) => ({
      ...item,
      extraction_mode: normalizeExtractionMode(item.extraction_mode),
    })),
  }));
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
  }).then((payload) => ({
    job: {
      ...payload.job,
      extraction_mode: normalizeExtractionMode(payload.job.extraction_mode),
    },
  }));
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
  }>(withPlatform("/lab/instagram/status", platform)).then((payload) => ({
    ...payload,
    extraction_mode: normalizeExtractionMode(payload.extraction_mode),
  }));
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
  ).then((payload) => ({
    items: payload.items.map(normalizeExtractionConfig),
  }));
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
  }).then(normalizeExtractionConfig);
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
  }).then(normalizeExtractionConfig);
}

export function deleteExtractionConfig(platform: PlatformName, configId: string) {
  return request<{ deleted: boolean }>(
    withPlatform(`/social-extraction-configs/${configId}`, platform),
    {
      method: "DELETE",
    },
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

export function logoutPlatformSession(platform: PlatformName, accountId: string) {
  return request<any>(
    withPlatform(`/social-accounts/${accountId}/auth/logout`, platform),
    {
      method: "POST",
    },
  );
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

export function getPipelineStatus(platform: PlatformName) {
  return request<PipelineStatus>(withPlatform("/pipelines/instagram/status", platform));
}

export function getLatestExecution(platform: PlatformName) {
  return request<PipelineExecutionSummary | null>(
    withPlatform("/pipelines/instagram/executions/latest", platform),
  );
}

export function getRecentJobs(platform: PlatformName) {
  return request<{ items: PipelineExecutionSummary[] }>(
    withPlatform("/pipelines/instagram/executions", platform),
  );
}

export function runDiscoverOnce(payload: PipelineActionPayload) {
  return request<any>("/pipelines/instagram/run-discover-once", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function runFullPipelineOnce(payload: PipelineActionPayload) {
  return request<any>("/pipelines/instagram/run-full-pipeline-once", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function startAutoPipeline(payload: PipelineActionPayload) {
  return request<any>("/pipelines/instagram/auto/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function stopAutoPipeline(platform: PlatformName) {
  return request<any>(withPlatform("/pipelines/instagram/auto/stop", platform), {
    method: "POST",
  });
}

export function retryJob(platform: PlatformName, jobId: string) {
  return request<any>(withPlatform(`/pipelines/instagram/jobs/${jobId}/retry`, platform), {
    method: "POST",
  });
}
