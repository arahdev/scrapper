import { request } from "./client";
import type { PublicLandingSummary } from "./types";

function toISODate(date: Date) {
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function getPublicLandingSummary(days = 7) {
  const today = new Date();
  const from = new Date(today.getFullYear(), today.getMonth(), today.getDate() - days + 1);
  const params = new URLSearchParams({
    date_from: toISODate(from),
    date_to: toISODate(today),
  });

  return request<PublicLandingSummary>(`/public/landing-summary?${params.toString()}`);
}
