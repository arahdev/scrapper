import type { AnalyticsQuery } from "@/lib/api/analytics";

export const defaultAnalyticsQuery: AnalyticsQuery = {
  dateRange: "7",
  issueId: null,
  platform: "",
  topic: "",
  entity: "",
  location: "",
  search: "",
};

export const volumeMetricOptions = [
  { label: "Contents", value: "contents" },
  { label: "Comments", value: "comments" },
  { label: "Engagement", value: "engagement" },
] as const;

export type VolumeMetric = (typeof volumeMetricOptions)[number]["value"];

export const volumeMetricColors: Record<VolumeMetric, string> = {
  contents: "#2563eb",
  comments: "#7c3aed",
  engagement: "#16a34a",
};

export const engagementMetricOptions = [
  { label: "Likes", value: "likes" },
  { label: "Comments", value: "comments" },
  { label: "Views", value: "views" },
] as const;

export type EngagementMetric = (typeof engagementMetricOptions)[number]["value"];
