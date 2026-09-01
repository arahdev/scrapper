import type { ApiEnvelope } from "./types";

const runtimeConfig = typeof window !== "undefined" ? window.__PORTAL_CONFIG__ : undefined;

export const API_BASE_URL = (runtimeConfig?.API_BASE_URL || "/api").replace(/\/$/, "");
export const GOOGLE_CLIENT_ID = runtimeConfig?.GOOGLE_CLIENT_ID || "";
export const AUTH_TOKEN_STORAGE_KEY = "portal_access_token";
export const REFRESH_TOKEN_STORAGE_KEY = "portal_refresh_token";

export function buildApiUrl(path: string) {
  return `${API_BASE_URL}${path}`;
}

export function getStoredAccessToken() {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
}

export function getStoredRefreshToken() {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
}

function storeAuthTokens(accessToken: string, refreshToken?: string | null) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, accessToken);
  if (refreshToken) {
    window.localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, refreshToken);
  }
}

export function persistAuthSession(payload: { access_token: string; refresh_token?: string | null }) {
  storeAuthTokens(payload.access_token, payload.refresh_token);
}

export function clearStoredAuthTokens() {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
}

function isEnvelope<T>(payload: unknown): payload is ApiEnvelope<T> {
  return Boolean(payload && typeof payload === "object" && "data" in payload);
}

function unwrapResponsePayload<T>(payload: unknown): T {
  return isEnvelope<T>(payload) ? payload.data : (payload as T);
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

type RequestOptions = {
  retryOnAuthError?: boolean;
};

async function attemptRefreshToken(): Promise<boolean> {
  const refreshToken = getStoredRefreshToken();
  const init: RequestInit = {
    method: "POST",
    credentials: "include",
  };

  if (refreshToken) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify({ refresh_token: refreshToken });
  }

  const response = await fetch(`${API_BASE_URL}/auth/refresh`, init);
  if (!response.ok) {
    return false;
  }

  const payload = unwrapResponsePayload<{ access_token: string; refresh_token?: string | null }>(await response.json());
  storeAuthTokens(payload.access_token, payload.refresh_token);
  return true;
}

export async function request<T>(
  path: string,
  init?: RequestInit,
  options?: RequestOptions,
): Promise<T> {
  const headers = new Headers(init?.headers);
  const token = getStoredAccessToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    const canRetry =
      response.status === 401 &&
      options?.retryOnAuthError !== false &&
      !path.startsWith("/auth/");
    if (canRetry) {
      const refreshed = await attemptRefreshToken().catch(() => false);
      if (refreshed) {
        return request<T>(path, init, { retryOnAuthError: false });
      }
      clearStoredAuthTokens();
    }
    throw await parseError(response);
  }

  const payload: unknown = await response.json();
  return unwrapResponsePayload<T>(payload);
}

export async function requestBlob(
  path: string,
  init?: RequestInit,
  options?: RequestOptions,
): Promise<Blob | null> {
  const headers = new Headers(init?.headers);
  const token = getStoredAccessToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    const canRetry =
      response.status === 401 &&
      options?.retryOnAuthError !== false &&
      !path.startsWith("/auth/");
    if (canRetry) {
      const refreshed = await attemptRefreshToken().catch(() => false);
      if (refreshed) {
        return requestBlob(path, init, { retryOnAuthError: false });
      }
      clearStoredAuthTokens();
    }
    throw await parseError(response);
  }

  if (response.status === 204) {
    return null;
  }
  return response.blob();
}
