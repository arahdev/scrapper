import { useState } from "react";
import { Button, Result, message } from "antd";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { GeoRegionLevel, PortalUser } from "@/lib/api/types";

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

export default function AnalyticsPortal({ activePath, currentUser, navigate, onLogout }: AnalyticsPortalProps) {
  const [query, setQuery] = useState<AnalyticsQuery>(defaultAnalyticsQuery);
  const [geoRegionLevel, setGeoRegionLevel] = useState<GeoRegionLevel>("province");
  const [logoutLoading, setLogoutLoading] = useState(false);
  const effectiveGeoRegionLevel = activePath === "/analytics/geographic" ? geoRegionLevel : "province";
  const { error, loading, overview } = useAnalyticsOverview(query);
  const portalData = usePortalIntelligence({
    geoIssueId: null,
    optionsPlatforms: overview?.options.platforms,
    overview,
    query,
    regionLevel: effectiveGeoRegionLevel,
  });

  const retry = () => setQuery((current) => ({ ...current }));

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
        (activePath === "/analytics" || activePath === "/portal/conversations" || activePath === "/analytics/conversations") && overview ? (
          <OverviewQuickFilters onQueryChange={setQuery} query={query} />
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
          navigate={navigate}
          onGeoRegionLevelChange={setGeoRegionLevel}
        />
      ) : null}
    </AnalyticsShell>
  );
}
