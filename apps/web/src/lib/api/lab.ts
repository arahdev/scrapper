import { request, withPlatform } from "./client";
import { normalizeExtractionMode } from "./normalizers";
import type { ExtractionMode, PlatformName } from "./types";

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

export function scrollPlatformLabAuto(
  platform: PlatformName,
  payload: {
    min_delay: number;
    max_delay: number;
    max_scroll: number;
    stop_after_no_new_items: number;
    max_posts?: number;
  },
) {
  return request<any>("/lab/instagram/scroll-auto", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform,
      ...payload,
    }),
  });
}

export function stopPlatformLabAutoScroll(platform: PlatformName) {
  return request<any>(withPlatform("/lab/instagram/scroll-auto/stop", platform), {
    method: "POST",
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
