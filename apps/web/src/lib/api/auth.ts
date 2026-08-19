import { request } from "./client";
import type { AuthLoginResponse, AuthTokenResponse, AuthTotpSetupResponse, AuthUser } from "./types";

type LoginPayload = {
  email: string;
  password: string;
};

type BootstrapPayload = LoginPayload & {
  display_name?: string | null;
};

export function bootstrapAdmin(payload: BootstrapPayload) {
  return request<AuthTokenResponse>("/auth/bootstrap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function login(payload: LoginPayload) {
  return request<AuthLoginResponse>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

function twoFactorHeaders(twoFactorToken: string) {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${twoFactorToken}`,
  };
}

export function startTotpSetup(twoFactorToken: string) {
  return request<AuthTotpSetupResponse>(
    "/auth/totp/setup",
    {
      method: "POST",
      headers: twoFactorHeaders(twoFactorToken),
    },
    { retryOnAuthError: false },
  );
}

export function verifyTotpSetup(twoFactorToken: string, code: string) {
  return request<AuthTokenResponse>(
    "/auth/totp/setup/verify",
    {
      method: "POST",
      headers: twoFactorHeaders(twoFactorToken),
      body: JSON.stringify({ code }),
    },
    { retryOnAuthError: false },
  );
}

export function verifyTotpLogin(twoFactorToken: string, code: string) {
  return request<AuthTokenResponse>(
    "/auth/totp/verify",
    {
      method: "POST",
      headers: twoFactorHeaders(twoFactorToken),
      body: JSON.stringify({ code }),
    },
    { retryOnAuthError: false },
  );
}

export function fetchCurrentUser() {
  return request<AuthUser>("/auth/me");
}

export function refreshToken(refresh_token: string) {
  return request<AuthTokenResponse>("/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token }),
  });
}

export function logout(refresh_token: string | null = null) {
  return request<{ logged_out: boolean }>("/auth/logout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token }),
  });
}
