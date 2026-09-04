import { useEffect, useMemo, useRef, useState } from "react";

import {
  getExecutionJobs,
  fetchHealth,
  fetchJobs,
  getExecutionDetail,
  getLatestExecution,
  getPlatformLabStatus,
  getPipelineStatus,
  getPipelineWorkerSessions,
  getRecentCycleSummaries,
  getRecentJobs,
  listExtractionConfigs,
  listPlatformAccounts,
  listPlatformTargetAccounts,
  listSocialPlatforms,
  restartPlatformLabBrowser,
  retryJob,
  runDiscoverOnce,
  runFullPipelineOnce,
  selectPlatformAccount,
  startAutoPipeline,
  stopAutoPipeline,
  updateAutoPipelineSchedule,
  type ExtractionConfig,
  type ExtractionJobDetailList,
  type PipelineCycleSummary,
  type PipelineExecutionSummary,
  type PipelineScheduleUpdatePayload,
  type PipelineStatus,
  type PipelineStatusMode,
  type PlatformName,
  type SocialAccount,
  type SocialPlatform,
  type SocialTargetAccount,
  type WorkerSessionStatus,
  type WorkerPoolSessionStatus,
} from "../../../lib/api";
import { type JobSummary, type RecentJobRow } from "../../../lib/app-helpers";
import {
  buildActionPayload,
  deriveCrawlMode,
  derivePipelineStats,
  validateBeforeAction,
} from "./pipelineDashboard.helpers";
import {
  ACTIVE_AUTO_REFRESH_INTERVAL_MS,
  ACTIVE_EXECUTION_STATUSES,
  type ActionKind,
  CRAWL_SETTINGS_DEFAULTS,
  IDLE_AUTO_REFRESH_INTERVAL_MS,
  INITIAL_LIMIT_DEFAULTS,
  INCREMENTAL_LIMIT_DEFAULTS,
  type HealthState,
  type UsePipelineDashboardOptions,
} from "./pipelineDashboard.types";

export function usePipelineDashboard({
  activePlatform,
  activePage,
  setActivePlatform,
}: UsePipelineDashboardOptions) {
  const [platforms, setPlatforms] = useState<SocialPlatform[]>([]);
  const [health, setHealth] = useState<HealthState | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [targetAccounts, setTargetAccounts] = useState<SocialTargetAccount[]>([]);
  const [extractionConfigs, setExtractionConfigs] = useState<ExtractionConfig[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [selectedTargetAccountIds, setSelectedTargetAccountIds] = useState<string[]>([]);
  const [selectedDiscoverConfigId, setSelectedDiscoverConfigId] = useState("");
  const [selectedCaptionConfigId, setSelectedCaptionConfigId] = useState("");
  const [selectedCommentsConfigId, setSelectedCommentsConfigId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [runCommentStage, setRunCommentStage] = useState(true);
  const [initialMaxPosts, setInitialMaxPosts] = useState(String(INITIAL_LIMIT_DEFAULTS.max_posts));
  const [incrementalMaxPosts, setIncrementalMaxPosts] = useState(
    String(INCREMENTAL_LIMIT_DEFAULTS.max_posts),
  );
  const [maxScroll, setMaxScroll] = useState(String(CRAWL_SETTINGS_DEFAULTS.max_scroll));
  const [stopAfterNoNew, setStopAfterNoNew] = useState(
    String(CRAWL_SETTINGS_DEFAULTS.stop_after_no_new_items),
  );
  const [minDelay, setMinDelay] = useState(String(CRAWL_SETTINGS_DEFAULTS.min_delay));
  const [maxDelay, setMaxDelay] = useState(String(CRAWL_SETTINGS_DEFAULTS.max_delay));
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isUpdatingSchedule, setIsUpdatingSchedule] = useState(false);
  const [pipelineStatus, setPipelineStatus] = useState<PipelineStatus | null>(null);
  const [latestExecution, setLatestExecution] = useState<PipelineExecutionSummary | null>(null);
  const [recentExecutions, setRecentExecutions] = useState<PipelineExecutionSummary[]>([]);
  const [recentCycleSummaries, setRecentCycleSummaries] = useState<PipelineCycleSummary[]>([]);
  const [pipelineApiUnavailable, setPipelineApiUnavailable] = useState(false);
  const [workerSession, setWorkerSession] = useState<WorkerSessionStatus | null>(null);
  const [workerPoolSessions, setWorkerPoolSessions] = useState<WorkerPoolSessionStatus[]>([]);
  const [workerSessionApiUnavailable, setWorkerSessionApiUnavailable] = useState(false);
  const [workerSessionBusy, setWorkerSessionBusy] = useState(false);
  const [selectedExecutionJobId, setSelectedExecutionJobId] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [selectedExecutionJobs, setSelectedExecutionJobs] = useState<ExtractionJobDetailList | null>(null);
  const isAutoRefreshingRef = useRef(false);

  const validAccounts = accounts.filter((account) => account.session_status === "VALID");
  const discoverConfigs = extractionConfigs.filter((config) => config.extraction_mode === "post");
  const captionConfigs = extractionConfigs.filter((config) => config.extraction_mode === "caption");
  const commentConfigs = extractionConfigs.filter((config) => config.extraction_mode === "comment");
  const selectedTargetAccounts = targetAccounts.filter((target) =>
    selectedTargetAccountIds.includes(String(target.id)),
  );
  const pipelineTargetUrl =
    selectedTargetAccounts.length === 1 ? selectedTargetAccounts[0].target_url : "";
  const activeTargetCount = targetAccounts.filter((target) => target.is_active !== false).length;

  async function loadPipelineWorkspace() {
    const [statusResult, workerPoolResult, latestResult, recentResult, cycleResult] = await Promise.allSettled([
      getPipelineStatus(activePlatform),
      getPipelineWorkerSessions(activePlatform),
      getLatestExecution(activePlatform),
      getRecentJobs(activePlatform),
      getRecentCycleSummaries(activePlatform),
    ]);

    const unavailable =
      (statusResult.status === "rejected" ||
        latestResult.status === "rejected" ||
        recentResult.status === "rejected" ||
        cycleResult.status === "rejected") &&
      !(
        statusResult.status === "fulfilled" ||
        latestResult.status === "fulfilled" ||
        recentResult.status === "fulfilled" ||
        cycleResult.status === "fulfilled"
      );

    setPipelineApiUnavailable(unavailable);
    setPipelineStatus(statusResult.status === "fulfilled" ? statusResult.value : null);
    setWorkerPoolSessions(
      workerPoolResult.status === "fulfilled" ? workerPoolResult.value.items : [],
    );
    setLatestExecution(latestResult.status === "fulfilled" ? latestResult.value : null);
    setRecentExecutions(recentResult.status === "fulfilled" ? recentResult.value.items : []);
    setRecentCycleSummaries(cycleResult.status === "fulfilled" ? cycleResult.value.items : []);
  }

  async function loadDashboard() {
    try {
      const dashboardPromise = Promise.all([
        fetchHealth(),
        fetchJobs(),
        listSocialPlatforms(),
        listPlatformAccounts(activePlatform),
        listPlatformTargetAccounts(activePlatform, {
          includeInactive: activePage === "instagram-targets",
        }),
        listExtractionConfigs(activePlatform),
      ]);
      const workerSessionResult = await Promise.allSettled([
        dashboardPromise,
        getPlatformLabStatus(activePlatform),
      ]);
      const dashboardResponse = workerSessionResult[0];
      if (dashboardResponse.status !== "fulfilled") {
        throw dashboardResponse.reason;
      }

      const [
        healthResponse,
        jobsResponse,
        platformsResponse,
        accountsResponse,
        targetAccountsResponse,
        extractionConfigsResponse,
      ] = dashboardResponse.value;

      setHealth(healthResponse);
      setJobs(jobsResponse.items);
      setPlatforms(platformsResponse.items);
      setAccounts(accountsResponse.items);
      setTargetAccounts(targetAccountsResponse.items);
      setExtractionConfigs(extractionConfigsResponse.items);

      const nextValidAccounts = accountsResponse.items.filter(
        (item) => item.session_status === "VALID",
      );
      setSelectedAccountId((current) => {
        if (current && nextValidAccounts.some((item) => item.id === current)) {
          return current;
        }
        return nextValidAccounts[0]?.id || "";
      });
      setSelectedTargetAccountIds((current) => {
        const availableIds = new Set(targetAccountsResponse.items.map((item) => String(item.id)));
        const nextSelected = current.filter((item) => availableIds.has(item));
        if (nextSelected.length) {
          return nextSelected;
        }
        return targetAccountsResponse.items[0] ? [String(targetAccountsResponse.items[0].id)] : [];
      });

      const workerSessionResponse = workerSessionResult[1];
      setWorkerSessionApiUnavailable(workerSessionResponse.status !== "fulfilled");
      setWorkerSession(workerSessionResponse.status === "fulfilled" ? workerSessionResponse.value : null);
      await loadPipelineWorkspace();
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : String(loadError));
    }
  }

  async function refreshWorkerSession() {
    try {
      setWorkerSessionBusy(true);
      const session = await getPlatformLabStatus(activePlatform);
      setWorkerSession(session);
      setWorkerSessionApiUnavailable(false);
      setStatusMessage("Worker session monitor berhasil diperbarui.");
    } catch (sessionError) {
      setWorkerSessionApiUnavailable(true);
      setStatusMessage(
        sessionError instanceof Error ? sessionError.message : String(sessionError),
      );
    } finally {
      setWorkerSessionBusy(false);
    }
  }

  async function handleSelectAccount(accountId: string) {
    if (!accountId) {
      setSelectedAccountId("");
      return;
    }
    await selectPlatformAccount(activePlatform, accountId);
    setSelectedAccountId(accountId);
  }

  async function restartWorkerBrowserSession() {
    if (!selectedAccountId) {
      setStatusMessage("Pilih account aktif sebelum restart browser worker.");
      return;
    }
    try {
      setWorkerSessionBusy(true);
      await handleSelectAccount(selectedAccountId);
      const session = await restartPlatformLabBrowser(activePlatform, selectedAccountId, true);
      setWorkerSession(session);
      setWorkerSessionApiUnavailable(false);
      setStatusMessage("Browser worker berhasil direstart.");
    } catch (sessionError) {
      setStatusMessage(
        sessionError instanceof Error ? sessionError.message : String(sessionError),
      );
    } finally {
      setWorkerSessionBusy(false);
    }
  }

  async function executeAction(action: ActionKind) {
    setIsSubmitting(true);
    setError(null);
    setStatusMessage(null);
    try {
      validateBeforeAction({
        action,
        activePlatform,
        platforms,
        selectedAccountId,
        selectedDiscoverConfigId,
        selectedCaptionConfigId,
        selectedCommentsConfigId,
        runCommentStage,
        maxScroll,
        stopAfterNoNew,
        initialMaxPosts,
        incrementalMaxPosts,
        minDelay,
        maxDelay,
        selectedTargetAccountIds,
      });
      await handleSelectAccount(selectedAccountId);
      const payload = buildActionPayload({
        activePlatform,
        selectedAccountId,
        selectedTargetAccountIds,
        maxScroll,
        stopAfterNoNew,
        minDelay,
        maxDelay,
        initialMaxPosts,
        incrementalMaxPosts,
        selectedDiscoverConfigId,
        selectedCaptionConfigId,
        selectedCommentsConfigId,
        runCommentStage,
      });

      if (action === "discover-once") {
        const dispatch = await runDiscoverOnce(payload);
        const firstItem = dispatch.items[0] || null;
        if (firstItem) {
          setSelectedExecutionJobId(firstItem.job_id);
          setLatestExecution(firstItem);
        }
        setRecentExecutions((current) => {
          const incomingIds = new Set(dispatch.items.map((item) => item.job_id));
          return [...dispatch.items, ...current.filter((item) => !incomingIds.has(item.job_id))].slice(0, 100);
        });
        setStatusMessage(
          `Run Discover Once telah dikirim untuk ${dispatch.total_targets} target.`,
        );
      } else if (action === "full-pipeline-once") {
        const dispatch = await runFullPipelineOnce(payload);
        const firstItem = dispatch.items[0] || null;
        if (firstItem) {
          setSelectedExecutionJobId(firstItem.job_id);
          setLatestExecution(firstItem);
        }
        setRecentExecutions((current) => {
          const incomingIds = new Set(dispatch.items.map((item) => item.job_id));
          return [...dispatch.items, ...current.filter((item) => !incomingIds.has(item.job_id))].slice(0, 100);
        });
        const skippedSuffix = dispatch.skipped_targets.length
          ? ` Target dilewati karena masih aktif: ${dispatch.skipped_targets.join(", ")}.`
          : "";
        setStatusMessage(
          `Run Full Pipeline Once sudah masuk queue untuk ${dispatch.total_targets} target.${skippedSuffix}`,
        );
      } else if (action === "start-auto") {
        await startAutoPipeline(payload);
        setStatusMessage("Start Auto Pipeline telah dikirim ke backend API untuk target terpilih.");
      } else {
        await stopAutoPipeline(activePlatform);
        setStatusMessage("Stop Auto Pipeline telah dikirim ke backend API.");
      }

      await loadDashboard();
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : String(submitError));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleRetryJob(jobId: string) {
    setIsSubmitting(true);
    setError(null);
    try {
      await retryJob(activePlatform, jobId);
      setStatusMessage(`Retry request untuk job ${jobId} telah dikirim.`);
      await loadDashboard();
    } catch (retryError) {
      setError(retryError instanceof Error ? retryError.message : String(retryError));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleCopyError(message: string | null) {
    if (!message) {
      setStatusMessage("Job ini tidak memiliki error message untuk disalin.");
      return;
    }
    try {
      await navigator.clipboard.writeText(message);
      setStatusMessage("Error message berhasil disalin.");
    } catch {
      setStatusMessage("Clipboard tidak tersedia di browser ini.");
    }
  }

  async function handleUpdateSchedule(payload: PipelineScheduleUpdatePayload) {
    setIsUpdatingSchedule(true);
    setError(null);
    setStatusMessage(null);
    try {
      const status = await updateAutoPipelineSchedule(activePlatform, payload);
      setPipelineStatus(status);
      setStatusMessage("Jadwal Auto Pipeline berhasil diperbarui.");
      await loadPipelineWorkspace();
    } catch (scheduleError) {
      setError(scheduleError instanceof Error ? scheduleError.message : String(scheduleError));
      throw scheduleError;
    } finally {
      setIsUpdatingSchedule(false);
    }
  }

  const visibleJobs = jobs.filter((job) => job.service === activePlatform);
  const stats = useMemo(() => derivePipelineStats(visibleJobs), [visibleJobs]);

  async function refreshExecutionDetail(jobId: string, page = 1) {
    setSelectedExecutionJobs(null);
    try {
      const [detail, jobsDetail] = await Promise.all([
        getExecutionDetail(activePlatform, jobId).catch(() => null),
        getExecutionJobs(activePlatform, jobId, page, 10).catch(() => ({
          items: [],
          page,
          page_size: 10,
          total_items: 0,
          total_pages: 0,
        })),
      ]);

      if (detail) {
        setLatestExecution((current) => (current?.job_id === detail.job_id ? detail : current));
        setRecentExecutions((current) => {
          const existing = current.find((item) => item.job_id === detail.job_id);
          if (existing) {
            return current.map((item) => (item.job_id === detail.job_id ? detail : item));
          }
          return [detail, ...current].slice(0, 100);
        });
      }

      setSelectedExecutionJobs(jobsDetail);
    } catch {
      setStatusMessage("Gagal mengambil detail social extraction jobs.");
    }
  }

  function selectExecutionJob(jobId: string) {
    setSelectedExecutionJobId(jobId);
    void refreshExecutionDetail(jobId, 1);
  }

  function changeSelectedExecutionJobsPage(page: number) {
    if (!selectedExecutionJobId) {
      return;
    }
    void refreshExecutionDetail(selectedExecutionJobId, page);
  }

  const recentJobRows: RecentJobRow[] = useMemo(() => {
    return recentExecutions.map((item) => ({
      ...item,
      source: "pipeline" as const,
    }));
  }, [recentExecutions]);
  const selectedExecution: RecentJobRow | null =
    recentJobRows.find((item) => item.job_id === selectedExecutionJobId) ||
    (latestExecution ? { ...latestExecution, source: "pipeline" as const } : null) ||
    recentJobRows[0] ||
    null;
  const effectivePipelineMode: PipelineStatusMode =
    pipelineStatus?.mode || (stats.running > 0 ? "manual" : "stopped");
  const hasActiveProcess =
    stats.queued > 0 ||
    stats.running > 0 ||
    recentJobRows.some((job) => ACTIVE_EXECUTION_STATUSES.has(job.status.toLowerCase()));
  const isExecutionHistoryAutoRefreshing = activePage === "running-jobs";
  const executionHistoryAutoRefreshIntervalMs =
    hasActiveProcess || isSubmitting
      ? ACTIVE_AUTO_REFRESH_INTERVAL_MS
      : IDLE_AUTO_REFRESH_INTERVAL_MS;
  const workerBrowserStatus: "online" | "stopped" = workerSession?.has_browser ? "online" : "stopped";
  const workerRuntimeLabel = workerSession?.has_browser
    ? workerSession.worker_busy
      ? "Busy"
      : workerSession.has_page
      ? "Busy"
      : "Idle"
    : "Stopped";
  const { hasLastCrawledAtField, specificTargetCrawlMode } = deriveCrawlMode(selectedTargetAccounts);

  useEffect(() => {
    void loadDashboard();
  }, [activePlatform, activePage]);

  useEffect(() => {
    if (!platforms.length) {
      return;
    }
    if (!platforms.some((item) => item.name === activePlatform)) {
      setActivePlatform(platforms[0].name);
    }
  }, [activePlatform, platforms, setActivePlatform]);

  useEffect(() => {
    if (!selectedExecutionJobId) {
      setSelectedExecutionJobs(null);
      return;
    }
    const executionExists = recentExecutions.some((item) => item.job_id === selectedExecutionJobId);
    if (!executionExists) {
      setSelectedExecutionJobId("");
      setSelectedExecutionJobs(null);
    }
  }, [recentExecutions, selectedExecutionJobId]);

  useEffect(() => {
    if (selectedDiscoverConfigId && discoverConfigs.some((config) => config.id === selectedDiscoverConfigId)) {
      return;
    }
    setSelectedDiscoverConfigId(discoverConfigs.at(-1)?.id || "");
  }, [discoverConfigs, selectedDiscoverConfigId]);

  useEffect(() => {
    if (selectedCaptionConfigId && captionConfigs.some((config) => config.id === selectedCaptionConfigId)) {
      return;
    }
    setSelectedCaptionConfigId(captionConfigs.at(-1)?.id || "");
  }, [captionConfigs, selectedCaptionConfigId]);

  useEffect(() => {
    if (selectedCommentsConfigId && commentConfigs.some((config) => config.id === selectedCommentsConfigId)) {
      return;
    }
    setSelectedCommentsConfigId(commentConfigs.at(-1)?.id || "");
  }, [commentConfigs, selectedCommentsConfigId]);

  useEffect(() => {
    if (!isExecutionHistoryAutoRefreshing) {
      return;
    }

    const intervalId = window.setInterval(() => {
      if (isAutoRefreshingRef.current) {
        return;
      }
      isAutoRefreshingRef.current = true;
      void loadDashboard().finally(() => {
        isAutoRefreshingRef.current = false;
      });
    }, executionHistoryAutoRefreshIntervalMs);

    return () => window.clearInterval(intervalId);
  }, [activePlatform, executionHistoryAutoRefreshIntervalMs, isExecutionHistoryAutoRefreshing]);

  return {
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
    recentCycleSummaries,
    recentJobRows,
    refreshExecutionDetail,
    refreshWorkerSession,
    restartWorkerBrowserSession,
    runCommentStage,
    selectedExecutionJobs,
    selectedAccountId,
    selectedCaptionConfigId,
    selectedCommentsConfigId,
    selectedDiscoverConfigId,
    selectedExecution,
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
    setSelectedExecutionJobId: selectExecutionJob,
    setSelectedExecutionJobsPage: changeSelectedExecutionJobsPage,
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
  };
}
