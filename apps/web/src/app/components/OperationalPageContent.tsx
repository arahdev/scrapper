import type { AuthUser, ExtractionConfig, PlatformName, SocialAccount, SocialTargetAccount } from "../../lib/api";
import type { PageId, RecentJobRow } from "../../lib/app-helpers";
import PlatformLabPage from "../../features/lab/pages/PlatformLabPage";
import RunningJobsPage from "../../features/pipeline/pages/RunningJobsPage";
import PlatformAccountsPage from "../../features/platform-accounts/pages/PlatformAccountsPage";
import PlatformTargetAccountsPage from "../../features/targets/pages/PlatformTargetAccountsPage";
import UserManagementPage from "../../features/user-management/pages/UserManagementPage";

type OperationalPageContentProps = {
  accounts: SocialAccount[];
  activePage: PageId;
  activePlatform: PlatformName;
  activeTargetCount: number;
  captionConfigs: ExtractionConfig[];
  commentConfigs: ExtractionConfig[];
  currentUser: AuthUser;
  discoverConfigs: ExtractionConfig[];
  effectivePipelineMode: "manual" | "auto_running" | "error" | "stopped";
  extractionConfigs: ExtractionConfig[];
  hasLastCrawledAtField: boolean;
  healthStatus: string | null;
  incrementalMaxPosts: string;
  initialMaxPosts: string;
  isExecutionHistoryAutoRefreshing: boolean;
  isSubmitting: boolean;
  maxDelay: string;
  maxScroll: string;
  minDelay: string;
  onCopyError: (message: string | null) => Promise<void>;
  onExecuteAction: (action: "discover-once" | "full-pipeline-once" | "start-auto" | "stop-auto") => Promise<void>;
  onInitialMaxPostsChange: (value: string) => void;
  onIncrementalMaxPostsChange: (value: string) => void;
  onMaxDelayChange: (value: string) => void;
  onMaxScrollChange: (value: string) => void;
  onMinDelayChange: (value: string) => void;
  onRefreshAccounts: () => Promise<void>;
  onRefreshConfigs: () => Promise<void>;
  onRefreshTargets: () => Promise<void>;
  onRefreshUsers: () => Promise<void>;
  onRetryJob: (jobId: string) => Promise<void>;
  onRunCommentStageChange: (value: boolean) => void;
  onSelectAccount: (accountId: string) => Promise<void>;
  onSelectExecutionJob: (jobId: string) => void;
  onSelectedCaptionConfigIdChange: (value: string) => void;
  onSelectedCommentsConfigIdChange: (value: string) => void;
  onSelectedDiscoverConfigIdChange: (value: string) => void;
  onSelectedTargetAccountChange: (value: string) => void;
  onStopAfterNoNewChange: (value: string) => void;
  onSync: () => Promise<void>;
  onTargetScopeChange: (value: "all_active_targets" | "specific_target") => void;
  onRefreshWorkerSession: () => Promise<void>;
  onRestartWorkerBrowserSession: () => Promise<void>;
  pipelineApiUnavailable: boolean;
  pipelineStatus: {
    mode: "manual" | "auto_running" | "error" | "stopped";
    started_at: string | null;
    last_scheduled_run_at: string | null;
    next_scheduled_run_at: string | null;
    interval_label: string | null;
    message: string | null;
  } | null;
  pipelineTargetUrl: string;
  platforms: Array<{ name: PlatformName; display_name: string }>;
  recentJobRows: RecentJobRow[];
  runCommentStage: boolean;
  selectedAccountId: string;
  selectedCaptionConfigId: string;
  selectedCommentsConfigId: string;
  selectedDiscoverConfigId: string;
  selectedExecution: RecentJobRow | null;
  selectedTargetAccountId: string;
  specificTargetCrawlMode: string;
  stats: {
    queued: number;
    running: number;
    failed: number;
  };
  statusMessage: string | null;
  stopAfterNoNew: string;
  targetAccounts: SocialTargetAccount[];
  targetScope: "all_active_targets" | "specific_target";
  users: AuthUser[];
  validAccounts: SocialAccount[];
  workerBrowserStatus: "online" | "stopped";
  workerRuntimeLabel: string;
  workerSession: {
    has_browser: boolean;
    has_context: boolean;
    has_page: boolean;
    url: string;
    title: string;
    candidate_count: number;
    active_index: number;
    next_button_selector?: string;
    session_state_available?: boolean;
    extraction_mode?: string;
    headless: boolean;
    worker_busy?: boolean;
    worker_queue_depth?: number;
    worker_queued_tasks?: number;
    worker_current_action?: string | null;
    worker_action_started_at?: string | null;
    worker_last_completed_at?: string | null;
    worker_last_error?: string | null;
    storage_state_path?: string | null;
  } | null;
  workerSessionApiUnavailable: boolean;
  workerSessionBusy: boolean;
};

export default function OperationalPageContent({
  accounts,
  activePage,
  activePlatform,
  activeTargetCount,
  captionConfigs,
  commentConfigs,
  currentUser,
  discoverConfigs,
  effectivePipelineMode,
  extractionConfigs,
  hasLastCrawledAtField,
  healthStatus,
  incrementalMaxPosts,
  initialMaxPosts,
  isExecutionHistoryAutoRefreshing,
  isSubmitting,
  maxDelay,
  maxScroll,
  minDelay,
  onCopyError,
  onExecuteAction,
  onInitialMaxPostsChange,
  onIncrementalMaxPostsChange,
  onMaxDelayChange,
  onMaxScrollChange,
  onMinDelayChange,
  onRefreshAccounts,
  onRefreshConfigs,
  onRefreshTargets,
  onRefreshUsers,
  onRetryJob,
  onRunCommentStageChange,
  onSelectAccount,
  onSelectExecutionJob,
  onSelectedCaptionConfigIdChange,
  onSelectedCommentsConfigIdChange,
  onSelectedDiscoverConfigIdChange,
  onSelectedTargetAccountChange,
  onStopAfterNoNewChange,
  onSync,
  onTargetScopeChange,
  onRefreshWorkerSession,
  onRestartWorkerBrowserSession,
  pipelineApiUnavailable,
  pipelineStatus,
  pipelineTargetUrl,
  platforms,
  recentJobRows,
  runCommentStage,
  selectedAccountId,
  selectedCaptionConfigId,
  selectedCommentsConfigId,
  selectedDiscoverConfigId,
  selectedExecution,
  selectedTargetAccountId,
  specificTargetCrawlMode,
  stats,
  statusMessage,
  stopAfterNoNew,
  targetAccounts,
  targetScope,
  users,
  validAccounts,
  workerBrowserStatus,
  workerRuntimeLabel,
  workerSession,
  workerSessionApiUnavailable,
  workerSessionBusy,
}: OperationalPageContentProps) {
  if (activePage === "running-jobs") {
    return (
      <RunningJobsPage
        activePlatform={activePlatform}
        platforms={platforms}
        healthStatus={healthStatus}
        stats={stats}
        selectedAccountId={selectedAccountId}
        validAccounts={validAccounts}
        onSelectAccount={onSelectAccount}
        targetScope={targetScope}
        onTargetScopeChange={onTargetScopeChange}
        activeTargetCount={activeTargetCount}
        selectedTargetAccountId={selectedTargetAccountId}
        onSelectedTargetAccountChange={onSelectedTargetAccountChange}
        targetAccounts={targetAccounts}
        pipelineTargetUrl={pipelineTargetUrl}
        specificTargetCrawlMode={specificTargetCrawlMode}
        hasLastCrawledAtField={hasLastCrawledAtField}
        maxScroll={maxScroll}
        onMaxScrollChange={onMaxScrollChange}
        stopAfterNoNew={stopAfterNoNew}
        onStopAfterNoNewChange={onStopAfterNoNewChange}
        minDelay={minDelay}
        onMinDelayChange={onMinDelayChange}
        maxDelay={maxDelay}
        onMaxDelayChange={onMaxDelayChange}
        initialMaxPosts={initialMaxPosts}
        onInitialMaxPostsChange={onInitialMaxPostsChange}
        incrementalMaxPosts={incrementalMaxPosts}
        onIncrementalMaxPostsChange={onIncrementalMaxPostsChange}
        selectedDiscoverConfigId={selectedDiscoverConfigId}
        onSelectedDiscoverConfigIdChange={onSelectedDiscoverConfigIdChange}
        discoverConfigs={discoverConfigs}
        selectedCaptionConfigId={selectedCaptionConfigId}
        onSelectedCaptionConfigIdChange={onSelectedCaptionConfigIdChange}
        captionConfigs={captionConfigs}
        selectedCommentsConfigId={selectedCommentsConfigId}
        onSelectedCommentsConfigIdChange={onSelectedCommentsConfigIdChange}
        commentConfigs={commentConfigs}
        runCommentStage={runCommentStage}
        onRunCommentStageChange={onRunCommentStageChange}
        isSubmitting={isSubmitting}
        onExecuteAction={onExecuteAction}
        onSync={onSync}
        workerBrowserStatus={workerBrowserStatus}
        workerRuntimeLabel={workerRuntimeLabel}
        workerSessionBusy={workerSessionBusy}
        onRefreshWorkerSession={onRefreshWorkerSession}
        onRestartWorkerBrowserSession={onRestartWorkerBrowserSession}
        workerSession={workerSession}
        workerSessionApiUnavailable={workerSessionApiUnavailable}
        effectivePipelineMode={effectivePipelineMode}
        pipelineStatus={pipelineStatus}
        statusMessage={statusMessage}
        pipelineApiUnavailable={pipelineApiUnavailable}
        selectedExecution={selectedExecution}
        recentJobRows={recentJobRows}
        isExecutionHistoryAutoRefreshing={isExecutionHistoryAutoRefreshing}
        onSelectExecutionJob={onSelectExecutionJob}
        onRetryJob={onRetryJob}
        onCopyError={onCopyError}
      />
    );
  }

  if (activePage === "user-management") {
    return (
      <UserManagementPage
        currentUser={currentUser}
        users={users}
        onRefreshUsers={onRefreshUsers}
      />
    );
  }

  if (activePage === "instagram-auth") {
    return (
      <PlatformAccountsPage
        accounts={accounts}
        platform={activePlatform}
        selectedAccountId={selectedAccountId}
        onSelectAccount={onSelectAccount}
        onRefreshAccounts={onRefreshAccounts}
      />
    );
  }

  if (activePage === "instagram-targets") {
    return (
      <PlatformTargetAccountsPage
        platform={activePlatform}
        targets={targetAccounts}
        onRefreshTargets={onRefreshTargets}
      />
    );
  }

  return (
    <PlatformLabPage
      accounts={accounts}
      platform={activePlatform}
      extractionConfigs={extractionConfigs}
      targets={targetAccounts}
      activeJobCount={stats.queued + stats.running}
      selectedAccountId={selectedAccountId}
      onSelectAccount={onSelectAccount}
      onRefreshConfigs={onRefreshConfigs}
    />
  );
}
