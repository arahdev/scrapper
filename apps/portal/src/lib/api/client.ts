import type { ApiEnvelope } from "./types";

const runtimeConfig = typeof window !== "undefined" ? window.__PORTAL_CONFIG__ : undefined;

export const API_BASE_URL = (runtimeConfig?.API_BASE_URL || "/api").replace(/\/$/, "");
export const GOOGLE_CLIENT_ID = runtimeConfig?.GOOGLE_CLIENT_ID || "";

function isEnvelope<T>(payload: unknown): payload is ApiEnvelope<T> {
  return Boolean(payload && typeof payload === "object" && "data" in payload);
}

async function parseError(response: Response): Promise<Error> {
  try {
    const payload = (await response.json()) as Partial<ApiEnvelope<unknown>> & { detail?: string };
    const firstError = payload.errors?.[0];
    const message = firstError?.message || payload.message || payload.detail || `Request gagal (${response.status}).`;
    return new Error(message);
  } catch {
    return new Error(`Request gagal (${response.status}).`);
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
  });

  if (!response.ok) {
    throw await parseError(response);
  }

  const payload: unknown = await response.json();
  return isEnvelope<T>(payload) ? payload.data : (payload as T);
}
