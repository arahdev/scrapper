import { request } from "./client";
import type { AdminSettings, ContentMaturitySettingsUpdatePayload } from "./types";

export function getAdminSettings() {
  return request<AdminSettings>("/admin/settings");
}

export function updateContentMaturitySettings(payload: ContentMaturitySettingsUpdatePayload) {
  return request<AdminSettings>("/admin/settings/content-maturity", {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}
