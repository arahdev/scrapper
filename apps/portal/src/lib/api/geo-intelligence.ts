import { request } from "./client";
import type {
  GeoContentsResponse,
  GeoIntelligenceQuery,
  GeoIntelligenceSummary,
  GeoPointsResponse,
  GeoRegionIssuesResponse,
  GeoRegionLevel,
  GeoRegionsResponse,
} from "./types";

export type GeoRegionsQuery = GeoIntelligenceQuery & {
  level?: GeoRegionLevel;
  limit?: number;
  parent_code?: string | null;
  search?: string | null;
};

export type GeoPointsQuery = GeoIntelligenceQuery & {
  limit?: number;
  north?: number | null;
  south?: number | null;
  east?: number | null;
  west?: number | null;
};

export type GeoContentsQuery = GeoIntelligenceQuery & {
  level: GeoRegionLevel;
  region_code: string;
  page?: number;
  page_size?: number;
};

export function getGeoIntelligenceSummary(query: GeoIntelligenceQuery = {}) {
  return request<GeoIntelligenceSummary>(`/portal/geo/summary${toPortalQueryString(query)}`);
}

export function getGeoIntelligenceRegions(query: GeoRegionsQuery = {}) {
  const { level = "province", limit = 50, ...filters } = query;
  return request<GeoRegionsResponse>(`/portal/geo/regions${toPortalQueryString({ ...filters, level, limit })}`);
}

export function getGeoIntelligencePoints(query: GeoPointsQuery = {}) {
  const { limit = 500, ...filters } = query;
  return request<GeoPointsResponse>(`/portal/geo/points${toPortalQueryString({ ...filters, limit })}`);
}

export function getGeoIntelligenceContents(query: GeoContentsQuery) {
  const { page = 1, page_size = 20, region_code, ...filters } = query;
  return request<GeoContentsResponse>(
    `/portal/geo/regions/${encodeURIComponent(region_code)}/contents${toPortalQueryString({ ...filters, page, page_size })}`,
  );
}

export function getGeoIntelligenceRegionIssues(query: GeoContentsQuery) {
  const { page = 1, page_size = 20, region_code, ...filters } = query;
  return request<GeoRegionIssuesResponse>(
    `/portal/geo/regions/${encodeURIComponent(region_code)}/issues${toPortalQueryString({ ...filters, page, page_size })}`,
  );
}

function toQueryString(query: Record<string, string | number | null | undefined>) {
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value === null || value === undefined || value === "") {
      return;
    }
    params.set(key, String(value));
  });
  const serialized = params.toString();
  return serialized ? `?${serialized}` : "";
}

function toPortalQueryString(query: Record<string, string | number | null | undefined>) {
  const { start_date, end_date, ...rest } = query;
  return toQueryString({
    ...rest,
    date_from: start_date,
    date_to: end_date,
  });
}
