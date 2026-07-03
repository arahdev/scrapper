import type { PlatformName } from "./types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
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

export function withPlatform(path: string, platform: PlatformName) {
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}platform=${encodeURIComponent(platform)}`;
}
