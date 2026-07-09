import { request, withPlatform } from "./client";
import { normalizeExtractionConfig } from "./normalizers";
import type {
  ExtractionConfig,
  ExtractionConfigColumn,
  ExtractionFieldOption,
  ExtractionMode,
  PlatformName,
} from "./types";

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
