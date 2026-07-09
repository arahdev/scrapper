import type { PlatformName } from "./types";

declare global {
  interface Window {
    __APP_CONFIG__?: {
      VITE_API_BASE_URL?: string;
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

function getStoredAccessToken() {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
}

function getStoredRefreshToken() {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
}

function storeAuthTokens(accessToken: string, refreshToken: string) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, accessToken);
  window.localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, refreshToken);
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
    const payload = (await response.json()) as { detail?: string };
    if (payload.detail) {
      detail = payload.detail;
    }
  } catch {
    // Ignore non-JSON error bodies.
  }
  return new Error(detail);
}

async function attemptRefreshToken(): Promise<boolean> {
  const refreshToken = getStoredRefreshToken();
  if (!refreshToken) {
    return false;
  }

  const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!response.ok) {
    return false;
  }

  const payload = (await response.json()) as {
    access_token: string;
    refresh_token: string;
  };
  storeAuthTokens(payload.access_token, payload.refresh_token);
  return true;
}

type RequestOptions = {
  retryOnAuthError?: boolean;
};

export function persistAuthSession(payload: { access_token: string; refresh_token: string }) {
  storeAuthTokens(payload.access_token, payload.refresh_token);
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
  return (await response.json()) as T;
}

export function withPlatform(path: string, platform: PlatformName) {
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}platform=${encodeURIComponent(platform)}`;
}
