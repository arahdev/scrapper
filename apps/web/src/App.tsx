import { useEffect, useState } from "react";
import { listUsers, type AuthUser } from "./lib/api";
import OperationalShell from "./app/components/OperationalShell";
import { usePlatformBootstrap } from "./app/hooks/usePlatformBootstrap";
import { useAuthSession } from "./features/auth/hooks/useAuthSession";
import LoginPage from "./features/auth/pages/LoginPage";
import PlatformLabPage from "./features/lab/pages/PlatformLabPage";
import { usePipelineDashboard } from "./features/pipeline/hooks/usePipelineDashboard";
import RunningJobsPage from "./features/pipeline/pages/RunningJobsPage";
import PlatformAccountsPage from "./features/platform-accounts/pages/PlatformAccountsPage";
import PlatformTargetAccountsPage from "./features/targets/pages/PlatformTargetAccountsPage";
import UserManagementPage from "./features/user-management/pages/UserManagementPage";
import { Card, CardContent } from "./components/ui/card";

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
    <OperationalShell
      activePage={activePage}
      activePlatform={activePlatform}
      currentUser={currentUser}
      healthEnvironment={health?.environment || null}
      healthStatus={health?.status || null}
      isSidebarCollapsed={isSidebarCollapsed}
      onLogout={onLogout}
      onRefreshData={refreshOperationalData}
      onSetActivePage={setActivePage}
      onSetActivePlatform={setActivePlatform}
      onToggleSidebar={() => setIsSidebarCollapsed((current) => !current)}
      platforms={platforms}
    >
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
    </OperationalShell>
  );
}
