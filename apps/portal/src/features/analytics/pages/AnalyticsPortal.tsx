import { useState } from "react";
import { Button, Result, message } from "antd";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { GeoRegionLevel } from "@/lib/api/types";
import type { PortalUser } from "@/lib/api/types";

import { AnalyticsContent } from "../components/AnalyticsContent";
import { AnalyticsShell, getAnalyticsPageTitle } from "../components/AnalyticsShell";
import { DashboardSkeleton } from "../components/DashboardSkeleton";
import { FilterBar } from "../components/FilterBar";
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
  const [geoIssueId, setGeoIssueId] = useState<number | null>(null);
  const [regionLevel, setRegionLevel] = useState<GeoRegionLevel>("province");
  const [logoutLoading, setLogoutLoading] = useState(false);
  const { error, loading, overview } = useAnalyticsOverview(query);
  const portalData = usePortalIntelligence({
    geoIssueId,
    optionsPlatforms: overview?.options.platforms,
    overview,
    query,
    regionLevel,
  });

  const updateQuery = (changes: Partial<AnalyticsQuery>) => {
    setQuery((current) => ({ ...current, ...changes }));
  };

  const resetFilters = () => setQuery(defaultAnalyticsQuery);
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
      onSearchChange={(search) => updateQuery({ search })}
      pageTitle={getAnalyticsPageTitle(activePath)}
      search={query.search}
    >
      <FilterBar query={query} options={overview?.options} onChange={updateQuery} onReset={resetFilters} />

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
          geoIssueId={geoIssueId}
          onGeoIssueChange={setGeoIssueId}
          onRegionLevelChange={setRegionLevel}
          overview={overview}
          portalData={portalData}
          query={query}
          regionLevel={regionLevel}
        />
      ) : null}
    </AnalyticsShell>
  );
}
