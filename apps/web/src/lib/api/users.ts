import { request } from "./client";
import type { AuthUser, UserListResponse } from "./types";

type UserCreatePayload = {
  email: string;
  password: string;
  display_name?: string | null;
  role?: string;
};

type UserStatusUpdatePayload = {
  is_active: boolean;
};

export function listUsers() {
  return request<UserListResponse>("/users");
}

export function createUser(payload: UserCreatePayload) {
  return request<AuthUser>("/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateUserStatus(userId: string, payload: UserStatusUpdatePayload) {
  return request<AuthUser>(`/users/${userId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
