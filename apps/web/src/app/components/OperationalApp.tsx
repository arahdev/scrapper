import { Alert } from "antd";
import type { AuthUser } from "../../lib/api";
import OperationalPageContent from "./OperationalPageContent";
import OperationalShell from "./OperationalShell";
import { usePlatformBootstrap } from "../hooks/usePlatformBootstrap";
import { usePipelineDashboard } from "../../features/pipeline/hooks/usePipelineDashboard";
import { useAdminSettings } from "../../features/admin-settings/hooks/useAdminSettings";
import { useUserManagement } from "../../features/user-management/hooks/useUserManagement";

type OperationalAppProps = {
  currentUser: AuthUser;
  onLogout: () => void;
};

export default function OperationalApp({ currentUser, onLogout }: OperationalAppProps) {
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
    adminSettings,
    adminSettingsError,
    isLoadingAdminSettings,
    isUpdatingAdminSettings,
    loadAdminSettings,
    updateContentMatureHours,
  } = useAdminSettings();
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
    handleUpdateSchedule,
    hasLastCrawledAtField,
    health,
    incrementalMaxPosts,
    initialMaxPosts,
    isExecutionHistoryAutoRefreshing,
    isSubmitting,
    isUpdatingSchedule,
    loadDashboard,
    maxDelay,
    maxScroll,
    minDelay,
    pipelineApiUnavailable,
    pipelineStatus,
    pipelineTargetUrl,
    platforms,
    recentJobRows,
    recentCycleSummaries,
    refreshExecutionDetail,
    refreshWorkerSession,
    restartWorkerBrowserSession,
    runCommentStage,
    selectedAccountId,
    selectedCaptionConfigId,
    selectedCommentsConfigId,
    selectedDiscoverConfigId,
    selectedExecution,
    selectedExecutionJobs,
    selectedTargetAccountIds,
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
    setSelectedExecutionJobsPage,
    setSelectedTargetAccountIds,
    setStopAfterNoNew,
    specificTargetCrawlMode,
    stats,
    statusMessage,
    stopAfterNoNew,
    targetAccounts,
    validAccounts,
    workerBrowserStatus,
    workerRuntimeLabel,
    workerPoolSessions,
    workerSession,
    workerSessionApiUnavailable,
    workerSessionBusy,
  } = usePipelineDashboard({
    activePlatform,
    activePage,
    setActivePlatform,
  });

  async function refreshOperationalData() {
    await Promise.all([loadDashboard(), loadUsers(), loadAdminSettings()]);
  }

  const visibleError = error || usersError || adminSettingsError;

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
        activePage={activePage}
        accountsPageProps={{
          accounts,
          platform: activePlatform,
          selectedAccountId,
          onSelectAccount: handleSelectAccount,
          onRefreshAccounts: refreshOperationalData,
        }}
        contentEnrichmentPageProps={{
          activePlatform,
          platforms,
        }}
        commentEnrichmentPageProps={{
          activePlatform,
          platforms,
        }}
        contentManagementPageProps={{
          activePlatform,
          platforms,
        }}
        geoIntelligencePageProps={{
          activePlatform,
          platforms,
        }}
        issueDetectionPageProps={{
          activePlatform,
          platforms,
        }}
        labPageProps={{
          accounts,
          platform: activePlatform,
          extractionConfigs,
          targets: targetAccounts,
          activeJobCount: stats.queued + stats.running,
          selectedAccountId,
          onSelectAccount: handleSelectAccount,
          onRefreshConfigs: refreshOperationalData,
        }}
        runningJobsPageProps={{
          activePlatform,
          platforms,
          healthStatus: health?.status || null,
          stats,
          selectedAccountId,
          validAccounts,
          onSelectAccount: handleSelectAccount,
          activeTargetCount,
          selectedTargetAccountIds,
          onSelectedTargetAccountsChange: setSelectedTargetAccountIds,
          targetAccounts,
          pipelineTargetUrl,
          specificTargetCrawlMode,
          hasLastCrawledAtField,
          maxScroll,
          onMaxScrollChange: setMaxScroll,
          stopAfterNoNew,
          onStopAfterNoNewChange: setStopAfterNoNew,
          minDelay,
          onMinDelayChange: setMinDelay,
          maxDelay,
          onMaxDelayChange: setMaxDelay,
          initialMaxPosts,
          onInitialMaxPostsChange: setInitialMaxPosts,
          incrementalMaxPosts,
          onIncrementalMaxPostsChange: setIncrementalMaxPosts,
          selectedDiscoverConfigId,
          onSelectedDiscoverConfigIdChange: setSelectedDiscoverConfigId,
          discoverConfigs,
          selectedCaptionConfigId,
          onSelectedCaptionConfigIdChange: setSelectedCaptionConfigId,
          captionConfigs,
          selectedCommentsConfigId,
          onSelectedCommentsConfigIdChange: setSelectedCommentsConfigId,
          commentConfigs,
          runCommentStage,
          onRunCommentStageChange: setRunCommentStage,
          isSubmitting,
          isUpdatingSchedule,
          onExecuteAction: executeAction,
          onUpdateSchedule: handleUpdateSchedule,
          onSync: refreshOperationalData,
          workerBrowserStatus,
          workerRuntimeLabel,
          workerSessionBusy,
          onRefreshWorkerSession: refreshWorkerSession,
          onRestartWorkerBrowserSession: restartWorkerBrowserSession,
          workerSession,
          workerPoolSessions,
          workerSessionApiUnavailable,
          effectivePipelineMode,
          pipelineStatus,
          statusMessage,
          pipelineApiUnavailable,
          selectedExecution,
          selectedExecutionJobs,
          recentCycleSummaries,
          recentJobRows,
          isExecutionHistoryAutoRefreshing,
          onSelectExecutionJob: setSelectedExecutionJobId,
          onRefreshExecutionDetail: refreshExecutionDetail,
          onSelectedExecutionJobsPageChange: setSelectedExecutionJobsPage,
          onRetryJob: handleRetryJob,
          onCopyError: handleCopyError,
        }}
        adminSettingsPageProps={{
          settings: adminSettings,
          isLoading: isLoadingAdminSettings,
          isUpdating: isUpdatingAdminSettings,
          onRefreshSettings: loadAdminSettings,
          onUpdateContentMatureHours: updateContentMatureHours,
        }}
        targetsPageProps={{
          platform: activePlatform,
          accounts,
          extractionConfigs,
          selectedAccountId,
          targets: targetAccounts,
          onSelectAccount: handleSelectAccount,
          onRefreshTargets: refreshOperationalData,
        }}
        userManagementPageProps={{
          currentUser,
          users,
          onRefreshUsers: refreshOperationalData,
        }}
      />

      {visibleError ? (
        <Alert
          type="error"
          showIcon
          message={visibleError}
          style={{ marginTop: 16 }}
        />
      ) : null}
    </OperationalShell>
  );
}
