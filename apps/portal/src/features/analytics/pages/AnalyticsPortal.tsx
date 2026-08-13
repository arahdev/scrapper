import { useState } from "react";
import { Button, Result, message } from "antd";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { PortalUser } from "@/lib/api/types";

import { AnalyticsContent } from "../components/AnalyticsContent";
import { AnalyticsShell, getAnalyticsPageTitle } from "../components/AnalyticsShell";
import { DashboardSkeleton } from "../components/DashboardSkeleton";
import { FilterBar } from "../components/FilterBar";
import { defaultAnalyticsQuery } from "../constants";
import { useAnalyticsOverview } from "../hooks/useAnalyticsOverview";

type AnalyticsPortalProps = {
  activePath: string;
  currentUser: PortalUser;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onLogout: () => Promise<void>;
};

export default function AnalyticsPortal({ activePath, currentUser, navigate, onLogout }: AnalyticsPortalProps) {
  const [query, setQuery] = useState<AnalyticsQuery>(defaultAnalyticsQuery);
  const [logoutLoading, setLogoutLoading] = useState(false);
  const { error, loading, overview } = useAnalyticsOverview(query);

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

      {loading && !overview ? <DashboardSkeleton /> : null}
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
      {overview ? <AnalyticsContent activePath={activePath} overview={overview} query={query} /> : null}
    </AnalyticsShell>
  );
}
