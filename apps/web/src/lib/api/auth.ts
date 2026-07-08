import { request } from "./client";
import type { AuthTokenResponse, AuthUser } from "./types";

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
  return request<AuthTokenResponse>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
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
