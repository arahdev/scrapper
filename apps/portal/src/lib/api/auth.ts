import { request } from "./client";
import type { AuthLoginResponse, AuthTokenResponse, AuthTotpSetupResponse, PortalUser } from "./types";

type EmailPasswordLoginPayload = {
  email: string;
  password: string;
};

export function getCurrentUser() {
  return request<PortalUser>("/auth/me");
}

export function refreshSession() {
  return request<AuthTokenResponse>("/auth/refresh", {
    method: "POST",
  });
}

export function loginWithGoogle(credential: string) {
  return request<AuthTokenResponse>("/auth/google", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ credential }),
  });
}

export function loginWithEmailPassword(payload: EmailPasswordLoginPayload) {
  return request<AuthLoginResponse>("/auth/login", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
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
  return request<AuthTotpSetupResponse>("/auth/totp/setup", {
    method: "POST",
    headers: twoFactorHeaders(twoFactorToken),
  });
}

export function verifyTotpSetup(twoFactorToken: string, code: string) {
  return request<AuthTokenResponse>("/auth/totp/setup/verify", {
    method: "POST",
    headers: twoFactorHeaders(twoFactorToken),
    body: JSON.stringify({ code }),
  });
}

export function verifyTotpLogin(twoFactorToken: string, code: string) {
  return request<AuthTokenResponse>("/auth/totp/verify", {
    method: "POST",
    headers: twoFactorHeaders(twoFactorToken),
    body: JSON.stringify({ code }),
  });
}

export function logout() {
  return request<{ logged_out: boolean }>("/auth/logout", {
    method: "POST",
  });
}
