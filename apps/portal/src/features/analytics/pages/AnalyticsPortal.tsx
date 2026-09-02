import { useEffect, useState, type SetStateAction } from "react";
import { Button, Result, message } from "antd";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { GeoRegionItem, GeoRegionLevel, PortalUser } from "@/lib/api/types";

import { AnalyticsContent, OverviewQuickFilters } from "../components/AnalyticsContent";
import { AnalyticsShell, getAnalyticsPageTitle } from "../components/AnalyticsShell";
import { DashboardSkeleton } from "../components/DashboardSkeleton";
import { defaultAnalyticsQuery } from "../constants";
import { useAnalyticsOverview } from "../hooks/useAnalyticsOverview";
import { usePortalIntelligence } from "../hooks/usePortalIntelligence";

type AnalyticsPortalProps = {
  activePath: string;
  currentUser: PortalUser;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onLogout: () => Promise<void>;
};

function rangeFromUrl() {
  const range = new URLSearchParams(window.location.search).get("range");
  if (range === "today") {
    return "1";
  }
  if (range === "7d") {
    return "7";
  }
  if (range === "30d") {
    return "30";
  }
  return defaultAnalyticsQuery.dateRange;
}

function rangeToUrlValue(dateRange: string) {
  if (dateRange === "1") {
    return "today";
  }
  if (dateRange === "30") {
    return "30d";
  }
  return "7d";
}

function issueIdFromUrl() {
  const value = Number(new URLSearchParams(window.location.search).get("issue_id"));
  return Number.isFinite(value) && value > 0 ? value : null;
}

export default function AnalyticsPortal({ activePath, currentUser, navigate, onLogout }: AnalyticsPortalProps) {
  const [query, setQuery] = useState<AnalyticsQuery>(() => ({
    ...defaultAnalyticsQuery,
    dateRange: rangeFromUrl(),
    issueId: issueIdFromUrl(),
  }));
  const [geoRegionLevel, setGeoRegionLevel] = useState<GeoRegionLevel>("province");
  const [geoFocusRegion, setGeoFocusRegion] = useState<GeoRegionItem | null>(null);
  const [logoutLoading, setLogoutLoading] = useState(false);
  const effectiveGeoRegionLevel = activePath === "/analytics/geographic" ? geoRegionLevel : "province";
  const geoParentCode = activePath === "/analytics/geographic" ? geoFocusRegion?.region_code ?? null : null;
  const { error, loading, overview } = useAnalyticsOverview(query);
  const portalData = usePortalIntelligence({
    geoIssueId: query.issueId ?? null,
    geoParentCode,
    isGeographicPage: activePath === "/analytics/geographic",
    optionsPlatforms: overview?.options.platforms,
    overview,
    query,
    regionLevel: effectiveGeoRegionLevel,
  });

  const retry = () => setQuery((current) => ({ ...current }));
  const handleGeoRegionLevelChange = (level: GeoRegionLevel) => {
    setGeoFocusRegion(null);
    setGeoRegionLevel(level);
  };

  useEffect(() => {
    const handlePopState = () => {
      setQuery((current) => ({ ...current, dateRange: rangeFromUrl(), issueId: issueIdFromUrl() }));
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const handleQueryChange = (updater: SetStateAction<AnalyticsQuery>) => {
    setQuery((current) => {
      const next = typeof updater === "function" ? updater(current) : updater;
      const url = new URL(window.location.href);
      url.searchParams.set("range", rangeToUrlValue(next.dateRange));
      if (next.issueId) {
        url.searchParams.set("issue_id", String(next.issueId));
      } else {
        url.searchParams.delete("issue_id");
      }
      window.history.replaceState({}, "", `${url.pathname}${url.search}`);
      return next;
    });
  };

  const handleLogout = async () => {
    setLogoutLoading(true);
    try {
      await onLogout();
      navigate("/", { replace: true });
    } catch (logoutError) {
      message.error(logoutError instanceof Error ? logoutError.message : "Logout gagal.");
    } finally {
      setLogoutLoading(false);
    }
  };

  return (
    <AnalyticsShell
      activePath={activePath}
      currentUser={currentUser}
      logoutLoading={logoutLoading}
      navigate={navigate}
      onLogout={handleLogout}
      pageActions={
        (
          activePath === "/analytics" ||
          activePath === "/analytics/issues" ||
          activePath === "/analytics/geographic" ||
          activePath === "/portal/conversations" ||
          activePath === "/analytics/conversations"
        ) && overview ? (
          <OverviewQuickFilters onQueryChange={handleQueryChange} query={query} />
        ) : null
      }
      pageTitle={getAnalyticsPageTitle(activePath)}
    >
      {(loading && !overview) || (portalData.loading && !overview) ? <DashboardSkeleton /> : null}
      {error ? (
        <Result
          className="state-card"
          status="warning"
          title="Dashboard belum bisa dimuat"
          subTitle={error}
          extra={
            <Button type="primary" onClick={retry}>
              Retry
            </Button>
          }
        />
      ) : null}
      {portalData.error ? (
        <Result
          className="state-card compact-state"
          status="warning"
          title="Sebagian data portal belum bisa dimuat"
          subTitle={portalData.error}
          extra={
            <Button type="primary" onClick={portalData.reload}>
              Retry portal data
            </Button>
          }
        />
      ) : null}
      {overview ? (
        <AnalyticsContent
          activePath={activePath}
          overview={overview}
          portalData={portalData}
          query={query}
          geoRegionLevel={geoRegionLevel}
          geoFocusRegion={geoFocusRegion}
          navigate={navigate}
          onGeoFocusRegionChange={setGeoFocusRegion}
          onGeoRegionLevelChange={handleGeoRegionLevelChange}
        />
      ) : null}
    </AnalyticsShell>
  );
}
