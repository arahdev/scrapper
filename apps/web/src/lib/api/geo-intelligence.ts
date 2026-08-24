import { request } from "./client";
import type {
  GeoIntelligenceQuery,
  GeoIntelligenceSummary,
  GeoPointsResponse,
  GeoRegionLevel,
  GeoRegionsResponse,
} from "./types";

export type GeoRegionsQuery = GeoIntelligenceQuery & {
  level?: GeoRegionLevel;
  limit?: number;
};

export type GeoPointsQuery = GeoIntelligenceQuery & {
  limit?: number;
  north?: number | null;
  south?: number | null;
  east?: number | null;
  west?: number | null;
};

export function getGeoIntelligenceSummary(query: GeoIntelligenceQuery = {}) {
  return request<GeoIntelligenceSummary>(`/geo-intelligence/summary${toQueryString(query)}`);
}

export function getGeoIntelligenceRegions(query: GeoRegionsQuery = {}) {
  const { level = "province", limit = 50, ...filters } = query;
  return request<GeoRegionsResponse>(
    `/geo-intelligence/regions${toQueryString({ ...filters, level, limit })}`,
  );
}

export function getGeoIntelligencePoints(query: GeoPointsQuery = {}) {
  const { limit = 500, ...filters } = query;
  return request<GeoPointsResponse>(`/geo-intelligence/points${toQueryString({ ...filters, limit })}`);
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
