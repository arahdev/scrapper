import { request } from "./client";
import type { SocialPlatform } from "./types";

export function fetchHealth() {
  return request<{ status: string; environment: string }>("/health");
}

export function listSocialPlatforms(activeOnly = true) {
  return request<{ items: SocialPlatform[] }>(
    `/social-platforms?active_only=${activeOnly ? "true" : "false"}`,
  );
}
