import { useEffect, useMemo, useRef, useState } from "react";

import {
  fetchHealth,
  fetchJobs,
  getLatestExecution,
  getPipelineStatus,
  getRecentJobs,
  listExtractionConfigs,
  listPlatformAccounts,
  listPlatformTargetAccounts,
  listSocialPlatforms,
  retryJob,
  runDiscoverOnce,
  runFullPipelineOnce,
  selectPlatformAccount,
  startAutoPipeline,
  stopAutoPipeline,
  type ExtractionConfig,
  type PipelineActionPayload,
  type PipelineExecutionSummary,
  type PipelineStatus,
  type PipelineStatusMode,
  type PlatformName,
  type SocialAccount,
  type SocialPlatform,
  type SocialTargetAccount,
  type TargetScope,
} from "../lib/api";
import {
  fallbackExecutionFromJob,
  isPositiveInteger,
  isValidUrl,
  platformLabel,
  type JobSummary,
  type RecentJobRow,
} from "../lib/app-helpers";

type HealthState = {
  status: string;
  environment: string;
};

type ActionKind = "discover-once" | "full-pipeline-once" | "start-auto" | "stop-auto";
const ACTIVE_EXECUTION_STATUSES = new Set(["pending", "queued", "running"]);
const AUTO_REFRESH_INTERVAL_MS = 5000;

const INITIAL_LIMIT_DEFAULTS = {
  max_scroll: 50,
  max_posts: 300,
  stop_after_no_new_items: 5,
} as const;

const INCREMENTAL_LIMIT_DEFAULTS = {
  max_scroll: 10,
  max_new_posts: 30,
  stop_after_existing_items: 15,
  stop_after_no_new_items: 3,
} as const;

type UsePipelineDashboardOptions = {
  activePlatform: PlatformName;
  setActivePlatform: (platform: PlatformName) => void;
};

export function usePipelineDashboard({
  activePlatform,
  setActivePlatform,
}: UsePipelineDashboardOptions) {
  const [platforms, setPlatforms] = useState<SocialPlatform[]>([]);
  const [health, setHealth] = useState<HealthState | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [targetAccounts, setTargetAccounts] = useState<SocialTargetAccount[]>([]);
  const [extractionConfigs, setExtractionConfigs] = useState<ExtractionConfig[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [targetScope, setTargetScope] = useState<TargetScope>("all_active_targets");
  const [selectedTargetAccountId, setSelectedTargetAccountId] = useState("");
  const [selectedDiscoverConfigId, setSelectedDiscoverConfigId] = useState("");
  const [selectedCaptionConfigId, setSelectedCaptionConfigId] = useState("");
  const [selectedCommentsConfigId, setSelectedCommentsConfigId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [targetUrl, setTargetUrl] = useState("https://www.instagram.com/");
  const [runCommentStage, setRunCommentStage] = useState(true);
  const [initialMaxScroll, setInitialMaxScroll] = useState(String(INITIAL_LIMIT_DEFAULTS.max_scroll));
  const [initialMaxPosts, setInitialMaxPosts] = useState(String(INITIAL_LIMIT_DEFAULTS.max_posts));
  const [initialStopAfterNoNew, setInitialStopAfterNoNew] = useState(
    String(INITIAL_LIMIT_DEFAULTS.stop_after_no_new_items),
  );
  const [incrementalMaxScroll, setIncrementalMaxScroll] = useState(
    String(INCREMENTAL_LIMIT_DEFAULTS.max_scroll),
  );
  const [incrementalMaxNewPosts, setIncrementalMaxNewPosts] = useState(
    String(INCREMENTAL_LIMIT_DEFAULTS.max_new_posts),
  );
  const [incrementalStopAfterExisting, setIncrementalStopAfterExisting] = useState(
    String(INCREMENTAL_LIMIT_DEFAULTS.stop_after_existing_items),
  );
  const [incrementalStopAfterNoNew, setIncrementalStopAfterNoNew] = useState(
    String(INCREMENTAL_LIMIT_DEFAULTS.stop_after_no_new_items),
  );
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [pipelineStatus, setPipelineStatus] = useState<PipelineStatus | null>(null);
  const [latestExecution, setLatestExecution] = useState<PipelineExecutionSummary | null>(null);
  const [recentExecutions, setRecentExecutions] = useState<PipelineExecutionSummary[]>([]);
  const [pipelineApiUnavailable, setPipelineApiUnavailable] = useState(false);
  const [selectedExecutionJobId, setSelectedExecutionJobId] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const isAutoRefreshingRef = useRef(false);

  const validAccounts = accounts.filter((account) => account.session_status === "VALID");
  const activePlatformItem = platforms.find((item) => item.name === activePlatform) || null;
  const discoverConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === "post",
  );
  const captionConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === "caption",
  );
  const commentConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === "comment",
  );
  const selectedTargetAccount =
    targetAccounts.find((target) => target.id === selectedTargetAccountId) || null;
  const pipelineTargetUrl = selectedTargetAccount?.target_url || targetUrl;
  const activeTargetCount = targetAccounts.filter((target) => target.is_active !== false).length;

  async function loadPipelineWorkspace() {
    const [statusResult, latestResult, recentResult] = await Promise.allSettled([
      getPipelineStatus(activePlatform),
      getLatestExecution(activePlatform),
      getRecentJobs(activePlatform),
    ]);

    const unavailable =
      (statusResult.status === "rejected" || latestResult.status === "rejected" || recentResult.status === "rejected") &&
      !(
        statusResult.status === "fulfilled" ||
        latestResult.status === "fulfilled" ||
        recentResult.status === "fulfilled"
      );

    setPipelineApiUnavailable(unavailable);
    setPipelineStatus(statusResult.status === "fulfilled" ? statusResult.value : null);
    setLatestExecution(latestResult.status === "fulfilled" ? latestResult.value : null);
    setRecentExecutions(recentResult.status === "fulfilled" ? recentResult.value.items : []);
  }

  async function loadDashboard() {
    try {
      const [
        healthResponse,
        jobsResponse,
        platformsResponse,
        accountsResponse,
        targetAccountsResponse,
        extractionConfigsResponse,
      ] = await Promise.all([
        fetchHealth(),
        fetchJobs(),
        listSocialPlatforms(),
        listPlatformAccounts(activePlatform),
        listPlatformTargetAccounts(activePlatform),
        listExtractionConfigs(activePlatform),
      ]);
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
      setSelectedTargetAccountId((current) => {
        if (current && targetAccountsResponse.items.some((item) => item.id === current)) {
          return current;
        }
        return targetAccountsResponse.items[0]?.id || "";
      });
      await loadPipelineWorkspace();
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : String(loadError));
    }
  }

  useEffect(() => {
    void loadDashboard();
  }, [activePlatform]);

  useEffect(() => {
    if (!platforms.length) {
      return;
    }
    if (!platforms.some((item) => item.name === activePlatform)) {
      setActivePlatform(platforms[0].name);
    }
  }, [activePlatform, platforms, setActivePlatform]);

  useEffect(() => {
    if (!activePlatformItem || targetUrl.trim()) {
      return;
    }
    setTargetUrl(`${activePlatformItem.base_url}/`);
  }, [activePlatformItem, targetUrl]);

  useEffect(() => {
    if (!selectedExecutionJobId) {
      return;
    }
    const executionExists = recentExecutions.some((item) => item.job_id === selectedExecutionJobId);
    const fallbackExists = jobs.some((item) => item.job_id === selectedExecutionJobId);
    if (!executionExists && !fallbackExists) {
      setSelectedExecutionJobId("");
    }
  }, [jobs, recentExecutions, selectedExecutionJobId]);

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

  async function handleSelectAccount(accountId: string) {
    if (!accountId) {
      setSelectedAccountId("");
      return;
    }
    await selectPlatformAccount(activePlatform, accountId);
    setSelectedAccountId(accountId);
  }

  function buildActionPayload(): PipelineActionPayload {
    return {
      platform: activePlatform,
      account_id: selectedAccountId,
      target_scope: targetScope,
      target_account_id:
        targetScope === "specific_target" ? selectedTargetAccountId || null : null,
      fallback_profile_url:
        targetScope === "specific_target" && !selectedTargetAccountId
          ? targetUrl.trim() || null
          : null,
      initial_limits: {
        max_scroll: Number(initialMaxScroll),
        max_posts: Number(initialMaxPosts),
        stop_after_no_new_items: Number(initialStopAfterNoNew),
      },
      incremental_limits: {
        max_scroll: Number(incrementalMaxScroll),
        max_new_posts: Number(incrementalMaxNewPosts),
        stop_after_existing_items: Number(incrementalStopAfterExisting),
        stop_after_no_new_items: Number(incrementalStopAfterNoNew),
      },
      stage_configs: {
        discover_config_id: selectedDiscoverConfigId,
        caption_config_id: selectedCaptionConfigId || null,
        comments_config_id: runCommentStage ? selectedCommentsConfigId || null : null,
        comments_enabled: runCommentStage,
      },
    };
  }

  function validateBeforeAction(action: ActionKind) {
    if (!selectedAccountId) {
      throw new Error(
        `Pilih account ${platformLabel(activePlatform, platforms)} sebelum menjalankan action.`,
      );
    }
    if (!selectedDiscoverConfigId) {
      throw new Error("Config Job 1 wajib dipilih.");
    }
    const requiresFullPipelineConfig =
      action === "full-pipeline-once" || action === "start-auto";
    if (requiresFullPipelineConfig && !selectedCaptionConfigId) {
      throw new Error("Config Job 2 wajib dipilih untuk full pipeline.");
    }
    if (requiresFullPipelineConfig && runCommentStage && !selectedCommentsConfigId) {
      throw new Error("Config Job 3 wajib dipilih saat comments aktif.");
    }

    const numericInputs = [
      { label: "Initial max_scroll", value: initialMaxScroll },
      { label: "Initial max_posts", value: initialMaxPosts },
      { label: "Initial stop_after_no_new_items", value: initialStopAfterNoNew },
      { label: "Incremental max_scroll", value: incrementalMaxScroll },
      { label: "Incremental max_new_posts", value: incrementalMaxNewPosts },
      { label: "Incremental stop_after_existing_items", value: incrementalStopAfterExisting },
      { label: "Incremental stop_after_no_new_items", value: incrementalStopAfterNoNew },
    ];
    const invalidInput = numericInputs.find((item) => !isPositiveInteger(item.value));
    if (invalidInput) {
      throw new Error(`${invalidInput.label} harus angka lebih dari 0.`);
    }

    if (action === "discover-once" || action === "full-pipeline-once") {
      if (targetScope !== "specific_target") {
        throw new Error("Run Once dipakai untuk Specific Target agar manual testing lebih jelas.");
      }
      if (!selectedTargetAccountId && !targetUrl.trim()) {
        throw new Error("Pilih target account atau isi fallback profile URL untuk Run Once.");
      }
      if (!selectedTargetAccountId && targetUrl.trim() && !isValidUrl(targetUrl.trim())) {
        throw new Error("Fallback Profile URL tidak valid.");
      }
    }
  }

  async function executeAction(action: ActionKind) {
    setIsSubmitting(true);
    setError(null);
    setStatusMessage(null);
    try {
      validateBeforeAction(action);
      await handleSelectAccount(selectedAccountId);
      const payload = buildActionPayload();

      if (action === "discover-once") {
        await runDiscoverOnce(payload);
        setStatusMessage("Run Discover Once telah dikirim ke backend API.");
      } else if (action === "full-pipeline-once") {
        await runFullPipelineOnce(payload);
        setStatusMessage("Run Full Pipeline Once telah dikirim ke backend API.");
      } else if (action === "start-auto") {
        await startAutoPipeline({
          ...payload,
          target_scope: "all_active_targets",
          target_account_id: null,
          fallback_profile_url: null,
        });
        setStatusMessage("Start Auto Pipeline telah dikirim ke backend API.");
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

  const visibleJobs = jobs.filter((job) => job.service === activePlatform);

  const stats = useMemo(() => {
    const queued = visibleJobs.filter((job) => job.status === "queued").length;
    const running = visibleJobs.filter((job) => job.status === "running").length;
    const succeeded = visibleJobs.filter((job) => job.status === "succeeded").length;
    const failed = visibleJobs.filter((job) => job.status === "failed").length;

    return { queued, running, succeeded, failed };
  }, [visibleJobs]);

  const fallbackRecentRows = useMemo(
    () => visibleJobs.map((job) => fallbackExecutionFromJob(job)),
    [visibleJobs],
  );
  const recentJobRows: RecentJobRow[] = recentExecutions.length
    ? recentExecutions.map((item) => ({ ...item, source: "pipeline" as const }))
    : fallbackRecentRows;
  const selectedExecution: RecentJobRow | null =
    recentJobRows.find((item) => item.job_id === selectedExecutionJobId) ||
    (latestExecution ? { ...latestExecution, source: "pipeline" as const } : null) ||
    recentJobRows[0] ||
    null;
  const effectivePipelineMode: PipelineStatusMode =
    pipelineStatus?.mode ||
    (stats.running > 0 ? "manual" : "stopped");
  const hasActiveProcess =
    stats.queued > 0 ||
    stats.running > 0 ||
    recentJobRows.some((job) => ACTIVE_EXECUTION_STATUSES.has(job.status.toLowerCase()));
  const commentsConfig =
    commentConfigs.find((config) => config.id === selectedCommentsConfigId) || null;
  const hasLastCrawledAtField = selectedTargetAccount
    ? Object.prototype.hasOwnProperty.call(selectedTargetAccount, "last_crawled_at")
    : false;
  const specificTargetCrawlMode = !selectedTargetAccount
    ? "Unknown"
    : !hasLastCrawledAtField
      ? "Unknown"
      : selectedTargetAccount.last_crawled_at
        ? "Incremental Crawl"
        : "Initial Crawl";

  useEffect(() => {
    if (!hasActiveProcess) {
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
    }, AUTO_REFRESH_INTERVAL_MS);

    return () => window.clearInterval(intervalId);
  }, [activePlatform, hasActiveProcess]);

  return {
    accounts,
    activePlatformItem,
    activeTargetCount,
    captionConfigs,
    commentConfigs,
    commentsConfig,
    discoverConfigs,
    effectivePipelineMode,
    error,
    executeAction,
    extractionConfigs,
    handleCopyError,
    handleRetryJob,
    handleSelectAccount,
    hasLastCrawledAtField,
    hasActiveProcess,
    health,
    incrementalMaxNewPosts,
    incrementalMaxScroll,
    incrementalStopAfterExisting,
    incrementalStopAfterNoNew,
    initialMaxPosts,
    initialMaxScroll,
    initialStopAfterNoNew,
    isSubmitting,
    loadDashboard,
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
    setIncrementalMaxNewPosts,
    setIncrementalMaxScroll,
    setIncrementalStopAfterExisting,
    setIncrementalStopAfterNoNew,
    setInitialMaxPosts,
    setInitialMaxScroll,
    setInitialStopAfterNoNew,
    setRunCommentStage,
    setSelectedCaptionConfigId,
    setSelectedCommentsConfigId,
    setSelectedDiscoverConfigId,
    setSelectedExecutionJobId,
    setSelectedTargetAccountId,
    setTargetScope,
    setTargetUrl,
    specificTargetCrawlMode,
    stats,
    statusMessage,
    targetAccounts,
    targetScope,
    targetUrl,
    validAccounts,
  };
}
