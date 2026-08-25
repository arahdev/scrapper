import { useCallback, useEffect, useState } from "react";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import { getCommentEnrichmentStatistics } from "@/lib/api/comment-enrichment";
import { listManagedSocialContents } from "@/lib/api/content-management";
import { getGeoIntelligenceRegions, getGeoIntelligenceSummary } from "@/lib/api/geo-intelligence";
import { listSocialIssues } from "@/lib/api/issue-detection";
import type {
  CommentEnrichmentStatisticsResponse,
  GeoIntelligenceSummary,
  GeoRegionItem,
  GeoRegionLevel,
  SocialContentManagementList,
  SocialIssueListItem,
} from "@/lib/api/types";

import { buildDateWindow, getDefaultPlatform } from "../portalModel";

type PortalIntelligenceState = {
  commentStats: CommentEnrichmentStatisticsResponse | null;
  contents: SocialContentManagementList;
  error: string | null;
  geoRegions: GeoRegionItem[];
  geoSummary: GeoIntelligenceSummary | null;
  issues: SocialIssueListItem[];
  loading: boolean;
};

const emptyContents: SocialContentManagementList = {
  items: [],
  page: 1,
  page_size: 8,
  total_items: 0,
  total_pages: 0,
};

export function usePortalIntelligence({
  geoIssueId,
  optionsPlatforms,
  query,
  regionLevel,
}: {
  geoIssueId: number | null;
  optionsPlatforms?: string[];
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
    const { dateFrom, dateTo } = buildDateWindow(query);
    setState((current) => ({ ...current, error: null, loading: true }));

    const [issuesResult, geoSummaryResult, geoRegionsResult, commentResult, contentsResult] = await Promise.allSettled([
      listSocialIssues(platform),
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
        platform,
        primary_topic: query.topic || null,
        start_date: dateFrom,
      }),
      getCommentEnrichmentStatistics(platform),
      listManagedSocialContents({
        keyword: query.search || null,
        page: 1,
        page_size: 8,
        platform,
        primary_topic: query.topic || null,
        published_from: dateFrom,
        published_to: dateTo,
        should_enrich: true,
      }),
    ]);

    const errors = [issuesResult, geoSummaryResult, geoRegionsResult, commentResult, contentsResult]
      .filter((result): result is PromiseRejectedResult => result.status === "rejected")
      .map((result) => (result.reason instanceof Error ? result.reason.message : "Data portal gagal dimuat."));

    setState({
      commentStats: commentResult.status === "fulfilled" ? commentResult.value : null,
      contents: contentsResult.status === "fulfilled" ? contentsResult.value : emptyContents,
      error: errors.length ? errors[0] : null,
      geoRegions: geoRegionsResult.status === "fulfilled" ? geoRegionsResult.value.items : [],
      geoSummary: geoSummaryResult.status === "fulfilled" ? geoSummaryResult.value : null,
      issues: issuesResult.status === "fulfilled" ? issuesResult.value.items : [],
      loading: false,
    });
  }, [geoIssueId, optionsPlatforms, query, regionLevel]);

  useEffect(() => {
    void load();
  }, [load]);

  return {
    ...state,
    platform: getDefaultPlatform(query, optionsPlatforms),
    reload: load,
  };
}
