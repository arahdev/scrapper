import type { ExtractionConfig, ExtractionMode } from "./types";

export function normalizeExtractionMode(mode: string | null | undefined): ExtractionMode {
  const normalized = String(mode || "").trim().toLowerCase();
  if (
    normalized === "post" ||
    normalized === "caption" ||
    normalized === "comment" ||
    normalized === "profile"
  ) {
    return normalized;
  }
  if (normalized === "instagram_profile_posts") {
    return "post";
  }
  if (normalized === "instagram_profile_description") {
    return "profile";
  }
  if (normalized === "instagram_post_captions") {
    return "caption";
  }
  if (normalized === "instagram_post_comments" || normalized === "generic") {
    return "comment";
  }
  return "comment";
}

export function normalizeExtractionConfig(config: ExtractionConfig): ExtractionConfig {
  return {
    ...config,
    extraction_mode: normalizeExtractionMode(config.extraction_mode),
  };
}
