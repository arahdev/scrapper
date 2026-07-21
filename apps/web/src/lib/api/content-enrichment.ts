import { request, withPlatform } from "./client";
import type {
  ContentEnrichmentRunPayload,
  ContentEnrichmentRunResponse,
  ContentEnrichmentStatus,
  PlatformName,
} from "./types";

export function getContentEnrichmentStatus(platform: PlatformName) {
  return request<ContentEnrichmentStatus>(
    withPlatform("/content-enrichment/status", platform),
  );
}

export function runContentEnrichment(payload: ContentEnrichmentRunPayload) {
  return request<ContentEnrichmentRunResponse>("/content-enrichment/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
