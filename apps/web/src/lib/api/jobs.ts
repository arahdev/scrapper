import { request } from "./client";
import { normalizeExtractionMode } from "./normalizers";
import type { ExtractionMode, PlatformName } from "./types";

export function fetchJobs() {
  return request<{
    items: Array<{
      job_id: string;
      service: string;
      status: string;
      assigned_worker?: string | null;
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
      assigned_worker?: string | null;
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
