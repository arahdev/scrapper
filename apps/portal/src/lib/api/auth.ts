import { request } from "./client";
import type { AuthTokenResponse, PortalUser } from "./types";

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

export function logout() {
  return request<{ logged_out: boolean }>("/auth/logout", {
    method: "POST",
  });
}
