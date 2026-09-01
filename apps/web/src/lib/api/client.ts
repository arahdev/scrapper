import type { PlatformName } from "./types";

declare global {
  interface Window {
    __APP_CONFIG__?: {
      VITE_API_BASE_URL?: string;
      VITE_LEAFLET_TILE_URL?: string;
      VITE_LEAFLET_TILE_ATTRIBUTION?: string;
    };
  }
}

const runtimeApiBaseUrl =
  typeof window !== "undefined" ? window.__APP_CONFIG__?.VITE_API_BASE_URL : undefined;

const API_BASE_URL =
  runtimeApiBaseUrl ??
  import.meta.env.VITE_API_BASE_URL ??
  "https://api.socialintelligence.my.id";
export const AUTH_TOKEN_STORAGE_KEY = "analytics_access_token";
export const REFRESH_TOKEN_STORAGE_KEY = "analytics_refresh_token";

export function getStoredAccessToken() {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
}

export function buildApiUrl(path: string) {
  return `${API_BASE_URL}${path}`;
}

function storeAuthTokens(accessToken: string) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, accessToken);
}

export function clearStoredAuthTokens() {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
}

async function parseError(response: Response): Promise<Error> {
  let detail = `Request failed with status ${response.status}`;
  try {
    const payload = (await response.json()) as {
      detail?: string;
      message?: string;
      errors?: Array<{
        field?: string | null;
        message?: string;
        code?: string;
      }>;
    };
    if (Array.isArray(payload.errors) && payload.errors.length > 0) {
      const firstError = payload.errors[0];
      const errorMessage = firstError?.message || payload.message;
      if (errorMessage) {
        detail = firstError?.field ? `${firstError.field}: ${errorMessage}` : errorMessage;
      }
    } else if (payload.message) {
      detail = payload.message;
    } else if (payload.detail) {
      detail = payload.detail;
    }
  } catch {
    // Ignore non-JSON error bodies.
  }
  return new Error(detail);
}

type ApiEnvelope<T> = {
  success: boolean;
  message: string;
  data: T;
  meta: unknown;
  errors: unknown;
};

function isApiEnvelope<T>(payload: unknown): payload is ApiEnvelope<T> {
  if (!payload || typeof payload !== "object") {
    return false;
  }
  return "success" in payload && "data" in payload;
}

function unwrapResponsePayload<T>(payload: unknown): T {
  if (isApiEnvelope<T>(payload)) {
    return payload.data;
  }
  return payload as T;
}

async function attemptRefreshToken(): Promise<boolean> {
  const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) {
    return false;
  }

  const payload = unwrapResponsePayload<{
    access_token: string;
  }>(await response.json());
  storeAuthTokens(payload.access_token);
  return true;
}

type RequestOptions = {
  retryOnAuthError?: boolean;
};

export function persistAuthSession(payload: { access_token: string }) {
  storeAuthTokens(payload.access_token);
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
      path !== "/auth/login" &&
      path !== "/auth/bootstrap" &&
      path !== "/auth/refresh";
    if (canRetry) {
      const refreshed = await attemptRefreshToken().catch(() => false);
      if (refreshed) {
        return request<T>(path, init, { retryOnAuthError: false });
      }
      clearStoredAuthTokens();
    }
    throw await parseError(response);
  }
  return unwrapResponsePayload<T>(await response.json());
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
      path !== "/auth/login" &&
      path !== "/auth/bootstrap" &&
      path !== "/auth/refresh";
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

export function withPlatform(path: string, platform: PlatformName) {
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}platform=${encodeURIComponent(platform)}`;
}
