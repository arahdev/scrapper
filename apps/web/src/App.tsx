import type { AuthUser } from "./lib/api";
import AppLoadingScreen from "./app/components/AppLoadingScreen";
import OperationalPageContent from "./app/components/OperationalPageContent";
import OperationalShell from "./app/components/OperationalShell";
import { usePlatformBootstrap } from "./app/hooks/usePlatformBootstrap";
import { useAuthSession } from "./features/auth/hooks/useAuthSession";
import LoginPage from "./features/auth/pages/LoginPage";
import { usePipelineDashboard } from "./features/pipeline/hooks/usePipelineDashboard";
import { useUserManagement } from "./features/user-management/hooks/useUserManagement";

export default function App() {
  const { error, signIn, signOut, status, user } = useAuthSession();

  if (status === "loading") {
    return <AppLoadingScreen />;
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
  const { loadUsers, users, usersError } = useUserManagement();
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

  async function refreshOperationalData() {
    await Promise.all([loadDashboard(), loadUsers()]);
  }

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
      <OperationalPageContent
        accounts={accounts}
        activePage={activePage}
        activePlatform={activePlatform}
        activeTargetCount={activeTargetCount}
        captionConfigs={captionConfigs}
        commentConfigs={commentConfigs}
        currentUser={currentUser}
        discoverConfigs={discoverConfigs}
        effectivePipelineMode={effectivePipelineMode}
        extractionConfigs={extractionConfigs}
        hasLastCrawledAtField={hasLastCrawledAtField}
        healthStatus={health?.status || null}
        incrementalMaxPosts={incrementalMaxPosts}
        initialMaxPosts={initialMaxPosts}
        isExecutionHistoryAutoRefreshing={isExecutionHistoryAutoRefreshing}
        isSubmitting={isSubmitting}
        maxDelay={maxDelay}
        maxScroll={maxScroll}
        minDelay={minDelay}
        onCopyError={handleCopyError}
        onExecuteAction={executeAction}
        onInitialMaxPostsChange={setInitialMaxPosts}
        onIncrementalMaxPostsChange={setIncrementalMaxPosts}
        onMaxDelayChange={setMaxDelay}
        onMaxScrollChange={setMaxScroll}
        onMinDelayChange={setMinDelay}
        onRefreshAccounts={refreshOperationalData}
        onRefreshConfigs={refreshOperationalData}
        onRefreshTargets={refreshOperationalData}
        onRefreshUsers={refreshOperationalData}
        onRetryJob={handleRetryJob}
        onRunCommentStageChange={setRunCommentStage}
        onSelectAccount={handleSelectAccount}
        onSelectExecutionJob={setSelectedExecutionJobId}
        onSelectedCaptionConfigIdChange={setSelectedCaptionConfigId}
        onSelectedCommentsConfigIdChange={setSelectedCommentsConfigId}
        onSelectedDiscoverConfigIdChange={setSelectedDiscoverConfigId}
        onSelectedTargetAccountChange={setSelectedTargetAccountId}
        onStopAfterNoNewChange={setStopAfterNoNew}
        onSync={refreshOperationalData}
        onTargetScopeChange={setTargetScope}
        onRefreshWorkerSession={refreshWorkerSession}
        onRestartWorkerBrowserSession={restartWorkerBrowserSession}
        pipelineApiUnavailable={pipelineApiUnavailable}
        pipelineStatus={pipelineStatus}
        pipelineTargetUrl={pipelineTargetUrl}
        platforms={platforms}
        recentJobRows={recentJobRows}
        runCommentStage={runCommentStage}
        selectedAccountId={selectedAccountId}
        selectedCaptionConfigId={selectedCaptionConfigId}
        selectedCommentsConfigId={selectedCommentsConfigId}
        selectedDiscoverConfigId={selectedDiscoverConfigId}
        selectedExecution={selectedExecution}
        selectedTargetAccountId={selectedTargetAccountId}
        specificTargetCrawlMode={specificTargetCrawlMode}
        stats={stats}
        statusMessage={statusMessage}
        stopAfterNoNew={stopAfterNoNew}
        targetAccounts={targetAccounts}
        targetScope={targetScope}
        users={users}
        validAccounts={validAccounts}
        workerBrowserStatus={workerBrowserStatus}
        workerRuntimeLabel={workerRuntimeLabel}
        workerSession={workerSession}
        workerSessionApiUnavailable={workerSessionApiUnavailable}
        workerSessionBusy={workerSessionBusy}
      />

      {visibleError ? <p className="error-banner">{visibleError}</p> : null}
    </OperationalShell>
  );
}
