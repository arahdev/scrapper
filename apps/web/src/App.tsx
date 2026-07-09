import { useEffect, useState } from "react";
import { listUsers, type AuthUser, type PlatformName } from "./lib/api";
import { pageTitle, platformLabel } from "./lib/app-helpers";
import { usePlatformBootstrap } from "./app/hooks/usePlatformBootstrap";
import { useAuthSession } from "./features/auth/hooks/useAuthSession";
import LoginPage from "./features/auth/pages/LoginPage";
import PlatformLabPage from "./features/lab/pages/PlatformLabPage";
import { usePipelineDashboard } from "./features/pipeline/hooks/usePipelineDashboard";
import RunningJobsPage from "./features/pipeline/pages/RunningJobsPage";
import PlatformAccountsPage from "./features/platform-accounts/pages/PlatformAccountsPage";
import PlatformTargetAccountsPage from "./features/targets/pages/PlatformTargetAccountsPage";
import UserManagementPage from "./features/user-management/pages/UserManagementPage";
import { Button } from "./components/ui/button";
import { Card, CardContent } from "./components/ui/card";
import { Select } from "./components/ui/select";

export default function App() {
  const { error, signIn, signOut, status, user } = useAuthSession();

  if (status === "loading") {
    return (
      <main className="grid min-h-screen place-items-center px-4 py-8">
        <Card className="w-full max-w-[360px] border-[var(--line)] bg-[rgba(255,255,252,0.9)] text-center">
          <CardContent className="p-6">
            <p className="mini-label">Analytics Console</p>
            <p className="m-0 font-semibold">Checking session...</p>
          </CardContent>
        </Card>
      </main>
    );
  }

  if (!user) {
    return <LoginPage error={error} onLogin={signIn} />;
  }

  return <OperationalApp currentUser={user} onLogout={() => void signOut()} />;
}

type OperationalAppProps = {
  currentUser: AuthUser;
  onLogout: () => void;
};

function OperationalApp({ currentUser, onLogout }: OperationalAppProps) {
  const {
    activePlatform,
    setActivePlatform,
    activePage,
    setActivePage,
    isSidebarCollapsed,
    setIsSidebarCollapsed,
  } = usePlatformBootstrap();
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [usersError, setUsersError] = useState<string | null>(null);
  const {
    accounts,
    activeTargetCount,
    captionConfigs,
    commentConfigs,
    discoverConfigs,
    effectivePipelineMode,
    error,
    executeAction,
    extractionConfigs,
    handleCopyError,
    handleRetryJob,
    handleSelectAccount,
    hasLastCrawledAtField,
    health,
    incrementalMaxPosts,
    initialMaxPosts,
    isExecutionHistoryAutoRefreshing,
    isSubmitting,
    loadDashboard,
    maxDelay,
    maxScroll,
    minDelay,
    pipelineApiUnavailable,
    pipelineStatus,
    pipelineTargetUrl,
    platforms,
    recentJobRows,
    refreshWorkerSession,
    restartWorkerBrowserSession,
    runCommentStage,
    selectedAccountId,
    selectedCaptionConfigId,
    selectedCommentsConfigId,
    selectedDiscoverConfigId,
    selectedExecution,
    selectedTargetAccountId,
    setIncrementalMaxPosts,
    setInitialMaxPosts,
    setMaxDelay,
    setMaxScroll,
    setMinDelay,
    setRunCommentStage,
    setSelectedCaptionConfigId,
    setSelectedCommentsConfigId,
    setSelectedDiscoverConfigId,
    setSelectedExecutionJobId,
    setSelectedTargetAccountId,
    setStopAfterNoNew,
    setTargetScope,
    specificTargetCrawlMode,
    stats,
    statusMessage,
    stopAfterNoNew,
    targetAccounts,
    targetScope,
    validAccounts,
    workerBrowserStatus,
    workerRuntimeLabel,
    workerSession,
    workerSessionApiUnavailable,
    workerSessionBusy,
  } = usePipelineDashboard({
    activePlatform,
    activePage,
    setActivePlatform,
  });

  async function loadUsers() {
    try {
      const usersResponse = await listUsers();
      setUsers(usersResponse.items);
      setUsersError(null);
    } catch (loadError) {
      setUsersError(loadError instanceof Error ? loadError.message : String(loadError));
      throw loadError;
    }
  }

  async function refreshOperationalData() {
    await Promise.all([loadDashboard(), loadUsers()]);
  }

  useEffect(() => {
    void loadUsers().catch(() => {});
  }, []);

  const visibleError = error || usersError;

  return (
    <div
      className={`app-shell grid min-h-screen ${
        isSidebarCollapsed
          ? "lg:grid-cols-[96px_minmax(0,1fr)]"
          : "lg:grid-cols-[288px_minmax(0,1fr)]"
      }`}
    >
      <aside
        className={`app-sidebar top-0 flex h-auto flex-col gap-6 border-b border-white/10 bg-[linear-gradient(180deg,rgba(18,44,34,0.97)_0%,rgba(19,57,43,0.96)_100%)] px-[22px] py-7 text-[#eef5ef] lg:sticky lg:h-screen lg:border-b-0 lg:border-r lg:border-r-white/10 ${
          isSidebarCollapsed ? "sidebar-collapsed" : ""
        }`}
      >
        <div className="sidebar-header">
          <div className="sidebar-brand">
            <p className="eyebrow">Analytics Console</p>
            <h1>Operations</h1>
            <p className="sidebar-copy">
              Dashboard operasional untuk orchestrasi scraping, monitoring worker, dan lab eksplorasi extractor.
            </p>
          </div>
          <button
            type="button"
            className="sidebar-toggle"
            onClick={() => setIsSidebarCollapsed((current) => !current)}
            aria-label={isSidebarCollapsed ? "Expand left sidebar" : "Collapse left sidebar"}
            aria-pressed={isSidebarCollapsed}
            title={isSidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {isSidebarCollapsed ? ">" : "<"}
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Primary">
          <button
            type="button"
            className={`nav-item ${activePage === "running-jobs" ? "active" : ""}`}
            onClick={() => setActivePage("running-jobs")}
            title="Running Jobs"
          >
            <span className="nav-kicker">01</span>
            <span className="nav-label">Running Jobs</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "user-management" ? "active" : ""}`}
            onClick={() => setActivePage("user-management")}
            title="User Management"
          >
            <span className="nav-kicker">02</span>
            <span className="nav-label">User Management</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-auth" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-auth")}
            title={`${platformLabel(activePlatform, platforms)} Auth`}
          >
            <span className="nav-kicker">03</span>
            <span className="nav-label">{platformLabel(activePlatform, platforms)} Auth</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-lab" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-lab")}
            title={`${platformLabel(activePlatform, platforms)} Lab`}
          >
            <span className="nav-kicker">04</span>
            <span className="nav-label">{platformLabel(activePlatform, platforms)} Lab</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-targets" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-targets")}
            title={`${platformLabel(activePlatform, platforms)} Targets`}
          >
            <span className="nav-kicker">05</span>
            <span className="nav-label">{platformLabel(activePlatform, platforms)} Targets</span>
          </button>
        </nav>

        <div className="sidebar-status mt-auto rounded-[20px] border border-white/10 bg-white/5 p-4">
          <p className="mini-label">API</p>
          <p className="sidebar-metric">
            {health?.status === "ok" ? "Healthy" : "Unknown"}
          </p>
          <p className="sidebar-subtle">
            Environment: {health?.environment || "loading"}
          </p>
          <div className="mt-4 border-t border-white/10 pt-4">
            <p className="mini-label">Signed In</p>
            <p className="m-0 truncate font-semibold">{currentUser.display_name || currentUser.email}</p>
            <p className="sidebar-subtle truncate">{currentUser.role}</p>
            <button
              type="button"
              className="mt-3 w-full rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/15"
              onClick={onLogout}
            >
              Logout
            </button>
          </div>
        </div>
      </aside>

      <main className="px-4 pb-8 pt-4 sm:px-[18px] sm:pb-10 sm:pt-5 lg:px-7 lg:pb-12 lg:pt-6">
        <header className="mb-6 flex flex-col items-stretch justify-between gap-4 lg:flex-row lg:items-start">
          <div>
            <p className="mini-label">Analytics Dashboard</p>
            <h2 className="m-0 text-[1.8rem] leading-none sm:text-[2.2rem] lg:text-[clamp(1.8rem,4vw,2.8rem)]">
              {pageTitle(activePage, activePlatform, platforms)}
            </h2>
          </div>
          <div className="flex items-center gap-3">
            {activePage !== "user-management" ? (
              <Select
                className="min-w-[180px] rounded-full border-[rgba(29,107,79,0.16)] bg-white/80 font-semibold text-[var(--accent-ink)] shadow-[0_10px_24px_rgba(25,44,32,0.06)]"
                value={activePlatform}
                onChange={(event) => setActivePlatform(event.target.value as PlatformName)}
              >
                {platforms.map((platform) => (
                  <option key={platform.name} value={platform.name}>
                    {platform.display_name}
                  </option>
                ))}
              </Select>
            ) : null}
            {activePage !== "instagram-lab" ? (
              <Button variant="secondary" type="button" onClick={() => void refreshOperationalData()}>
                Refresh Data
              </Button>
            ) : null}
          </div>
        </header>

        {activePage === "running-jobs" ? (
          <RunningJobsPage
            activePlatform={activePlatform}
            platforms={platforms}
            healthStatus={health?.status || null}
            stats={stats}
            selectedAccountId={selectedAccountId}
            validAccounts={validAccounts}
            onSelectAccount={handleSelectAccount}
            targetScope={targetScope}
            onTargetScopeChange={setTargetScope}
            activeTargetCount={activeTargetCount}
            selectedTargetAccountId={selectedTargetAccountId}
            onSelectedTargetAccountChange={setSelectedTargetAccountId}
            targetAccounts={targetAccounts}
            pipelineTargetUrl={pipelineTargetUrl}
            specificTargetCrawlMode={specificTargetCrawlMode}
            hasLastCrawledAtField={hasLastCrawledAtField}
            maxScroll={maxScroll}
            onMaxScrollChange={setMaxScroll}
            stopAfterNoNew={stopAfterNoNew}
            onStopAfterNoNewChange={setStopAfterNoNew}
            minDelay={minDelay}
            onMinDelayChange={setMinDelay}
            maxDelay={maxDelay}
            onMaxDelayChange={setMaxDelay}
            initialMaxPosts={initialMaxPosts}
            onInitialMaxPostsChange={setInitialMaxPosts}
            incrementalMaxPosts={incrementalMaxPosts}
            onIncrementalMaxPostsChange={setIncrementalMaxPosts}
            selectedDiscoverConfigId={selectedDiscoverConfigId}
            onSelectedDiscoverConfigIdChange={setSelectedDiscoverConfigId}
            discoverConfigs={discoverConfigs}
            selectedCaptionConfigId={selectedCaptionConfigId}
            onSelectedCaptionConfigIdChange={setSelectedCaptionConfigId}
            captionConfigs={captionConfigs}
            selectedCommentsConfigId={selectedCommentsConfigId}
            onSelectedCommentsConfigIdChange={setSelectedCommentsConfigId}
            commentConfigs={commentConfigs}
            runCommentStage={runCommentStage}
            onRunCommentStageChange={setRunCommentStage}
            isSubmitting={isSubmitting}
            onExecuteAction={executeAction}
            onSync={refreshOperationalData}
            workerBrowserStatus={workerBrowserStatus}
            workerRuntimeLabel={workerRuntimeLabel}
            workerSessionBusy={workerSessionBusy}
            onRefreshWorkerSession={refreshWorkerSession}
            onRestartWorkerBrowserSession={restartWorkerBrowserSession}
            workerSession={workerSession}
            workerSessionApiUnavailable={workerSessionApiUnavailable}
            effectivePipelineMode={effectivePipelineMode}
            pipelineStatus={pipelineStatus}
            statusMessage={statusMessage}
            pipelineApiUnavailable={pipelineApiUnavailable}
            selectedExecution={selectedExecution}
            recentJobRows={recentJobRows}
            isExecutionHistoryAutoRefreshing={isExecutionHistoryAutoRefreshing}
            onSelectExecutionJob={setSelectedExecutionJobId}
            onRetryJob={handleRetryJob}
            onCopyError={handleCopyError}
          />
        ) : activePage === "user-management" ? (
          <UserManagementPage
            currentUser={currentUser}
            users={users}
            onRefreshUsers={refreshOperationalData}
          />
        ) : activePage === "instagram-auth" ? (
          <PlatformAccountsPage
            accounts={accounts}
            platform={activePlatform}
            selectedAccountId={selectedAccountId}
            onSelectAccount={handleSelectAccount}
            onRefreshAccounts={refreshOperationalData}
          />
        ) : activePage === "instagram-targets" ? (
          <PlatformTargetAccountsPage
            platform={activePlatform}
            targets={targetAccounts}
            onRefreshTargets={refreshOperationalData}
          />
        ) : (
          <PlatformLabPage
            accounts={accounts}
            platform={activePlatform}
            extractionConfigs={extractionConfigs}
            targets={targetAccounts}
            activeJobCount={stats.queued + stats.running}
            selectedAccountId={selectedAccountId}
            onSelectAccount={handleSelectAccount}
            onRefreshConfigs={refreshOperationalData}
          />
        )}

        {visibleError ? <p className="error-banner">{visibleError}</p> : null}
      </main>
    </div>
  );
}
