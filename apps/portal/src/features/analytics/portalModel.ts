import type { AnalyticsKpi, AnalyticsPoint, GeoRegionItem, SocialIssueListItem } from "@/lib/api/types";

import type { AnalyticsQuery } from "@/lib/api/analytics";

export type PortalSection = "overview" | "issues" | "geographic";
export type IssueFilter = "all" | "rapid" | "active" | "cooling" | "closed";

export function sectionFromPath(path: string): PortalSection {
  if (path === "/analytics/issues") {
    return "issues";
  }
  if (path === "/analytics/geographic") {
    return "geographic";
  }
  return "overview";
}

export function pathFromSection(section: PortalSection) {
  if (section === "issues") {
    return "/analytics/issues";
  }
  if (section === "geographic") {
    return "/analytics/geographic";
  }
  return "/analytics";
}

export function getDefaultPlatform(query: AnalyticsQuery, platforms?: string[]) {
  return query.platform || platforms?.[0] || "instagram";
}

export function buildDateWindow(query: AnalyticsQuery) {
  const days = Number(query.dateRange || 7);
  const today = new Date();
  const from = new Date(today.getFullYear(), today.getMonth(), today.getDate() - days + 1);
  return {
    dateFrom: toISODate(from),
    dateTo: toISODate(today),
  };
}

export function findKpi(kpis: AnalyticsKpi[], key: string): AnalyticsKpi {
  return kpis.find((kpi) => kpi.key === key) ?? { key, label: key, value: 0, previous_value: 0, delta_percent: null };
}

export function formatNumber(value: number | string | null | undefined) {
  return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(Number(value) || 0);
}

export function formatCompact(value: number | string | null | undefined) {
  return new Intl.NumberFormat("id-ID", {
    compactDisplay: "short",
    maximumFractionDigits: 1,
    notation: "compact",
  }).format(Number(value) || 0);
}

export function formatPercent(value: number | string | null | undefined) {
  return `${formatNumber(value)}%`;
}

export function formatDateTime(value: string | null | undefined) {
  if (!value) {
    return "-";
  }
  return new Intl.DateTimeFormat("id-ID", {
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    month: "short",
    timeZone: "Asia/Jakarta",
    timeZoneName: "short",
    year: "numeric",
  }).format(new Date(value));
}

export function formatTimeOnly(value: string | null | undefined) {
  if (!value) {
    return "-";
  }
  return new Intl.DateTimeFormat("id-ID", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Jakarta",
    timeZoneName: "short",
  }).format(new Date(value));
}

export function timeAgo(value: string | null | undefined) {
  if (!value) {
    return "Belum ada timestamp";
  }
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) {
    return "Timestamp tidak valid";
  }
  const diffMinutes = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (diffMinutes < 1) {
    return "Baru saja";
  }
  if (diffMinutes < 60) {
    return `${diffMinutes} min ago`;
  }
  const diffHours = Math.round(diffMinutes / 60);
  if (diffHours < 24) {
    return `${diffHours} jam ago`;
  }
  return `${Math.round(diffHours / 24)} hari ago`;
}

export function lifecycleLabel(status: string | null | undefined) {
  const normalized = String(status || "").toUpperCase();
  if (normalized === "COOLING_DOWN") {
    return "COOLING DOWN";
  }
  if (!normalized) {
    return "UNKNOWN";
  }
  return normalized.replace(/_/g, " ");
}

export function lifecycleTone(status: string | null | undefined) {
  const normalized = String(status || "").toUpperCase();
  if (normalized === "ACTIVE") {
    return "active";
  }
  if (normalized === "COOLING_DOWN") {
    return "cooling";
  }
  if (normalized === "CLOSED") {
    return "closed";
  }
  return "neutral";
}

export function getIssueWarningSignal(issue: SocialIssueListItem) {
  const firstSeen = new Date(issue.first_seen_at).getTime();
  const hoursSinceFirstSeen = Number.isNaN(firstSeen) ? Number.POSITIVE_INFINITY : (Date.now() - firstSeen) / 3600000;
  if (issue.status === "ACTIVE" && hoursSinceFirstSeen <= 48) {
    return "EMERGING";
  }
  return null;
}

export function issueLocation(issue: SocialIssueListItem) {
  return issue.primary_location || issue.location || issue.locations?.[0] || "Location unavailable";
}

export function issueEntities(issue: SocialIssueListItem) {
  const entities = [issue.main_entity, ...(issue.related_entities ?? [])]
    .filter((value): value is string => Boolean(value && value.trim()))
    .filter((value, index, items) => items.indexOf(value) === index);
  return entities.length ? entities : ["Entity unavailable"];
}

export function buildIssueImportanceSummary(issue: SocialIssueListItem) {
  const parts = [
    `${formatCompact(issue.content_count)} monitored contents are assigned to this issue`,
    `lifecycle is ${lifecycleLabel(issue.status)}`,
    `last observed ${timeAgo(issue.last_seen_at).toLowerCase()}`,
  ];
  const location = issueLocation(issue);
  if (location !== "Location unavailable") {
    parts.push(`main location is ${location}`);
  }
  return `${parts.join(", ")}.`;
}

export function filterIssues(issues: SocialIssueListItem[], filter: IssueFilter, search: string) {
  const normalizedSearch = search.trim().toLowerCase();
  return issues.filter((issue) => {
    const matchesSearch =
      !normalizedSearch ||
      [
        issue.issue_name,
        issue.canonical_event_summary,
        issue.primary_topic,
        issue.subtopic,
        issue.main_entity,
        issue.location,
        issue.primary_location,
        ...(issue.related_entities ?? []),
        ...(issue.locations ?? []),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(normalizedSearch);

    if (!matchesSearch) {
      return false;
    }
    if (filter === "rapid") {
      return getIssueWarningSignal(issue) !== null;
    }
    if (filter === "active") {
      return issue.status === "ACTIVE";
    }
    if (filter === "cooling") {
      return issue.status === "COOLING_DOWN";
    }
    if (filter === "closed") {
      return issue.status === "CLOSED";
    }
    return true;
  });
}

export function newestIssueTimestamp(issues: SocialIssueListItem[], points: AnalyticsPoint[]) {
  const issueTimes = issues.map((issue) => issue.last_seen_at).filter(Boolean);
  if (issueTimes.length) {
    return issueTimes.sort((a, b) => new Date(b).getTime() - new Date(a).getTime())[0];
  }
  return points.length ? points[points.length - 1].date : null;
}

export function growthUnavailableLabel() {
  return "Growth data unavailable";
}

export function matchIssuesForRegion(issues: SocialIssueListItem[], region: GeoRegionItem) {
  const needle = region.region_name.toLowerCase();
  return issues.filter((issue) => {
    const fields = [issue.location, issue.primary_location, ...(issue.locations ?? [])].filter(Boolean).join(" ").toLowerCase();
    return fields.includes(needle);
  });
}

function toISODate(date: Date) {
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}
