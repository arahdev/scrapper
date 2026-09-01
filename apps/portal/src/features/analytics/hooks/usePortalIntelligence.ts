import { useCallback, useEffect, useState } from "react";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import { getGeoIntelligenceRegions, getGeoIntelligenceSummary } from "@/lib/api/geo-intelligence";
import type {
  AnalyticsOverview,
  CommentEnrichmentStatisticsResponse,
  GeoIntelligenceSummary,
  GeoRegionItem,
  GeoRegionLevel,
  HighEngagementContentItem,
  SocialContentManagementList,
  SocialIssueListItem,
} from "@/lib/api/types";

import { buildDateWindow, getDefaultPlatform } from "../portalModel";

type HighEngagementContentList = Omit<SocialContentManagementList, "items"> & {
  items: HighEngagementContentItem[];
};

type PortalIntelligenceState = {
  commentStats: CommentEnrichmentStatisticsResponse | null;
  contents: HighEngagementContentList;
  error: string | null;
  geoRegions: GeoRegionItem[];
  geoSummary: GeoIntelligenceSummary | null;
  issues: SocialIssueListItem[];
  loading: boolean;
};

const emptyContents: HighEngagementContentList = {
  items: [],
  page: 1,
  page_size: 8,
  total_items: 0,
  total_pages: 0,
};

export function usePortalIntelligence({
  geoIssueId,
  geoParentCode = null,
  isGeographicPage = false,
  optionsPlatforms,
  overview,
  query,
  regionLevel,
}: {
  geoIssueId: number | null;
  geoParentCode?: string | null;
  isGeographicPage?: boolean;
  optionsPlatforms?: string[];
  overview: AnalyticsOverview | null;
  query: AnalyticsQuery;
  regionLevel: GeoRegionLevel;
}) {
  const [state, setState] = useState<PortalIntelligenceState>({
    commentStats: null,
    contents: emptyContents,
    error: null,
    geoRegions: [],
    geoSummary: null,
    issues: [],
    loading: true,
  });

  const load = useCallback(async () => {
    const platform = getDefaultPlatform(query, optionsPlatforms);
    if (!overview) {
      setState({
        commentStats: null,
        contents: emptyContents,
        error: null,
        geoRegions: [],
        geoSummary: null,
        issues: [],
        loading: false,
      });
      return;
    }

    const baseState = buildStateFromOverview(overview, platform);
    const needsGeoRefresh = isGeographicPage || geoIssueId !== null || regionLevel !== "province";
    if (!needsGeoRefresh) {
      setState(baseState);
      return;
    }

    const { dateFrom, dateTo } = buildDateWindow(query);
    setState({ ...baseState, error: null, geoRegions: [], geoSummary: null, loading: true });

    const [geoSummaryResult, geoRegionsResult] = await Promise.allSettled([
      getGeoIntelligenceSummary({
        end_date: dateTo,
        issue_id: geoIssueId,
        platform,
        primary_topic: query.topic || null,
        start_date: dateFrom,
      }),
      getGeoIntelligenceRegions({
        end_date: dateTo,
        issue_id: geoIssueId,
        level: regionLevel,
        limit: 60,
        parent_code: geoParentCode,
        platform,
        primary_topic: query.topic || null,
        start_date: dateFrom,
      }),
    ]);

    const errors = [geoSummaryResult, geoRegionsResult]
      .filter((result): result is PromiseRejectedResult => result.status === "rejected")
      .map((result) => (result.reason instanceof Error ? result.reason.message : "Data portal gagal dimuat."));

    setState({
      ...baseState,
      error: errors.length ? errors[0] : null,
      geoRegions: geoRegionsResult.status === "fulfilled" ? geoRegionsResult.value.items : [],
      geoSummary: geoSummaryResult.status === "fulfilled" ? geoSummaryResult.value : null,
      loading: false,
    });
  }, [geoIssueId, geoParentCode, isGeographicPage, optionsPlatforms, overview, query, regionLevel]);

  useEffect(() => {
    void load();
  }, [load]);

  return {
    ...state,
    platform: getDefaultPlatform(query, optionsPlatforms),
    reload: load,
  };
}

function buildStateFromOverview(overview: AnalyticsOverview, platform: string): PortalIntelligenceState {
  const contents = overview.high_engagement_contents?.items ?? [];
  return {
    commentStats: overview.comment_coverage ? { platform, summary: overview.comment_coverage } : null,
    contents: {
      items: contents,
      page: 1,
      page_size: Math.max(contents.length, 8),
      total_items: contents.length,
      total_pages: contents.length ? 1 : 0,
    },
    error: null,
    geoRegions: overview.geo_regions ?? [],
    geoSummary: overview.geo_summary ?? null,
    issues: overview.issues ?? overview.emerging_issues ?? overview.top_issues ?? [],
    loading: false,
  };
}
