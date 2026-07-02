import { useEffect, useMemo, useState } from "react";
import {
  fetchHealth,
  fetchJobs,
  type ExtractionMode,
  getLatestExecution,
  getPipelineStatus,
  getRecentJobs,
  listSocialPlatforms,
  type PlatformName,
  listPlatformAccounts,
  listExtractionConfigs,
  listPlatformTargetAccounts,
  retryJob,
  selectPlatformAccount,
  startAutoPipeline,
  stopAutoPipeline,
  type SocialAccount,
  type ExtractionConfig,
  type PipelineActionPayload,
  type PipelineExecutionSummary,
  type PipelineStageProgress,
  type PipelineStatus,
  type PipelineStatusMode,
  type SocialPlatform,
  type SocialTargetAccount,
  type TargetScope,
  runDiscoverOnce,
  runFullPipelineOnce,
} from "./lib/api";
import PlatformAccountsPage from "./components/PlatformAccountsPage";
import PlatformLab from "./components/PlatformLab";
import PlatformTargetAccountsPage from "./components/PlatformTargetAccountsPage";
import { Button } from "./components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./components/ui/card";
import { Checkbox } from "./components/ui/checkbox";
import { Input } from "./components/ui/input";
import { Select } from "./components/ui/select";

type HealthState = {
  status: string;
  environment: string;
};

type JobSummary = {
  job_id: string;
  service: string;
  status: string;
  target_url: string;
  created_at: string;
  updated_at: string | null;
  error: string | null;
  result: {
    title?: string;
    candidate_count?: number;
    extracted_row_count?: number;
  } | null;
  extraction_mode: ExtractionMode;
};

type PageId = "running-jobs" | "instagram-auth" | "instagram-targets" | "instagram-lab";
type ActionKind = "discover-once" | "full-pipeline-once" | "start-auto" | "stop-auto";
type RecentJobRow = PipelineExecutionSummary & {
  source: "pipeline" | "jobs-fallback";
};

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

function formatDate(value: string | null) {
  if (!value) {
    return "-";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function platformLabel(platform: PlatformName, platforms: SocialPlatform[]) {
  return platforms.find((item) => item.name === platform)?.display_name || platform;
}

function pageTitle(page: PageId, platform: PlatformName, platforms: SocialPlatform[]) {
  if (page === "running-jobs") {
    return `${platformLabel(platform, platforms)} Operational Workspace`;
  }
  if (page === "instagram-auth") {
    return `${platformLabel(platform, platforms)} Account Session Manager`;
  }
  if (page === "instagram-targets") {
    return `${platformLabel(platform, platforms)} Target Account Registry`;
  }
  return `${platformLabel(platform, platforms)} Direct Scraping Lab`;
}

function extractionConfigOptionLabel(
  config: ExtractionConfig,
  configs: ExtractionConfig[],
) {
  const duplicateCount = configs.filter(
    (item) =>
      item.extraction_mode === config.extraction_mode &&
      item.name.trim().toLowerCase() === config.name.trim().toLowerCase(),
  ).length;
  if (duplicateCount <= 1) {
    return config.name;
  }
  return `${config.name} (${formatDate(config.created_at)})`;
}

function formatPipelineMode(mode: PipelineStatusMode) {
  if (mode === "manual") {
    return "Manual";
  }
  if (mode === "auto_running") {
    return "Auto Running";
  }
  if (mode === "error") {
    return "Error";
  }
  return "Stopped";
}

function formatDurationFromDates(startedAt: string | null, finishedAt: string | null) {
  if (!startedAt || !finishedAt) {
    return "-";
  }

  const started = new Date(startedAt);
  const finished = new Date(finishedAt);
  if (Number.isNaN(started.getTime()) || Number.isNaN(finished.getTime())) {
    return "-";
  }

  const totalSeconds = Math.max(0, Math.round((finished.getTime() - started.getTime()) / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;

  if (hours > 0) {
    return `${hours}j ${minutes}m`;
  }
  if (minutes > 0) {
    return `${minutes}m ${seconds}d`;
  }
  return `${seconds}d`;
}

function isPositiveInteger(value: string) {
  return Number.isInteger(Number(value)) && Number(value) > 0;
}

function isValidUrl(value: string) {
  try {
    new URL(value);
    return true;
  } catch {
    return false;
  }
}

function flattenStageProgress(progress: PipelineStageProgress | null | undefined) {
  if (!progress) {
    return {
      found: null,
      new: null,
      processed: null,
      failed: null,
    };
  }

  const found = progress.job_1?.found ?? null;
  const nextNew = progress.job_1?.new ?? null;
  const processed =
    progress.job_3?.processed ?? progress.job_2?.processed ?? null;
  const failed =
    progress.job_3?.failed ?? progress.job_2?.failed ?? null;

  return {
    found,
    new: nextNew,
    processed,
    failed,
  };
}

function fallbackExecutionFromJob(job: JobSummary): RecentJobRow {
  return {
    job_id: job.job_id,
    execution_type: "manual_once",
    job_type: job.extraction_mode,
    target_account: job.target_url,
    status: job.status,
    started_at: job.created_at,
    finished_at: job.updated_at,
    duration: formatDurationFromDates(job.created_at, job.updated_at),
    error_message: job.error,
    found: job.result?.candidate_count ?? null,
    new: null,
    processed: job.result?.extracted_row_count ?? null,
    failed: job.error ? 1 : 0,
    stage_progress: null,
    source: "jobs-fallback",
  };
}

export default function App() {
  const [activePlatform, setActivePlatform] = useState<PlatformName>("instagram");
  const [activePage, setActivePage] = useState<PageId>("running-jobs");
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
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
  const validAccounts = accounts.filter((account) => account.session_status === "VALID");
  const activePlatformItem = platforms.find((item) => item.name === activePlatform) || null;
  const discoverConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === "instagram_profile_posts",
  );
  const captionConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === "instagram_post_captions",
  );
  const commentConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === "generic",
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
  }, [activePlatform, platforms]);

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
    if ((action === "full-pipeline-once" || action === "start-auto") && !selectedCaptionConfigId) {
      throw new Error("Config Job 2 wajib dipilih untuk full pipeline.");
    }
    if (runCommentStage && !selectedCommentsConfigId) {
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
            <p className="eyebrow">KawalData</p>
            <h1>Ops Console</h1>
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
            className={`nav-item ${activePage === "instagram-auth" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-auth")}
            title={`${platformLabel(activePlatform, platforms)} Auth`}
          >
            <span className="nav-kicker">02</span>
            <span className="nav-label">{platformLabel(activePlatform, platforms)} Auth</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-lab" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-lab")}
            title={`${platformLabel(activePlatform, platforms)} Lab`}
          >
            <span className="nav-kicker">03</span>
            <span className="nav-label">{platformLabel(activePlatform, platforms)} Lab</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-targets" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-targets")}
            title={`${platformLabel(activePlatform, platforms)} Targets`}
          >
            <span className="nav-kicker">04</span>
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
            {activePage !== "instagram-lab" ? (
              <Button variant="secondary" type="button" onClick={() => void loadDashboard()}>
                Refresh Data
              </Button>
            ) : null}
          </div>
        </header>

        {activePage === "running-jobs" ? (
          <>
            <section className="mb-7">
              <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
                <div>
                  <p className="mini-label">Overview</p>
                  <h3 className="m-0">Pipeline status and run control</h3>
                </div>
                <p className="section-copy">
                  Pisahkan kebutuhan manual testing dengan scheduler. Run Once fokus ke satu target,
                  sedangkan Auto Pipeline memproses semua target aktif.
                </p>
              </div>

              <div className="metric-grid">
                <Card className="metric-card">
                  <CardContent className="p-5">
                    <p className="metric-label">Queued</p>
                    <p className="metric-value">{stats.queued}</p>
                    <p className="metric-foot">Menunggu dieksekusi</p>
                  </CardContent>
                </Card>
                <Card className="metric-card">
                  <CardContent className="p-5">
                    <p className="metric-label">Running</p>
                    <p className="metric-value">{stats.running}</p>
                    <p className="metric-foot">Sedang diproses worker</p>
                  </CardContent>
                </Card>
                <Card className="metric-card">
                  <CardContent className="p-5">
                    <p className="metric-label">Active Targets</p>
                    <p className="metric-value">{activeTargetCount}</p>
                    <p className="metric-foot">Target Instagram aktif di registry</p>
                  </CardContent>
                </Card>
                <Card className="metric-card alert">
                  <CardContent className="p-5">
                    <p className="metric-label">Failed</p>
                    <p className="metric-value">{stats.failed}</p>
                    <p className="metric-foot">Perlu investigasi</p>
                  </CardContent>
                </Card>
              </div>

              <div className="overview-grid">
                <Card className="command-panel">
                  <CardHeader className="panel-header">
                    <div>
                      <p className="mini-label">Command Center</p>
                      <CardTitle>{platformLabel(activePlatform, platforms)} Operational Workspace</CardTitle>
                    </div>
                    <span className="status-chip online">{health?.status || "loading"}</span>
                  </CardHeader>

                  <CardContent className="pt-0">
                    <div className="job-form">
                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Execution Context</p>
                        <label className="grid gap-2" htmlFor="job-account-id">
                          <span>{platformLabel(activePlatform, platforms)} Account</span>
                          <Select
                            id="job-account-id"
                            value={selectedAccountId}
                            onChange={(event) => void handleSelectAccount(event.target.value)}
                          >
                            <option value="">Pilih account</option>
                            {validAccounts.map((account) => (
                              <option key={account.id} value={account.id}>
                                {account.label}
                                {account.username ? ` (@${account.username})` : ""}
                              </option>
                            ))}
                          </Select>
                        </label>
                        {!validAccounts.length ? (
                          <p className="status-text small">
                            Belum ada account dengan session VALID. Selesaikan login dulu di menu
                            Instagram Auth.
                          </p>
                        ) : null}
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Target Scope</p>
                        <label className="grid gap-2" htmlFor="target-scope">
                          <span>Execution Scope</span>
                          <Select
                            id="target-scope"
                            value={targetScope}
                            onChange={(event) => setTargetScope(event.target.value as TargetScope)}
                          >
                            <option value="all_active_targets">All Active Targets</option>
                            <option value="specific_target">Specific Target</option>
                          </Select>
                        </label>

                        {targetScope === "all_active_targets" ? (
                          <div className="briefing-note">
                            Auto Pipeline will process all active Instagram target accounts.
                            <br />
                            Total active targets: {activeTargetCount}
                          </div>
                        ) : (
                          <>
                            <label className="grid gap-2" htmlFor="job-target-account">
                              <span>Registered Target Account</span>
                              <Select
                                id="job-target-account"
                                value={selectedTargetAccountId}
                                onChange={(event) => setSelectedTargetAccountId(event.target.value)}
                              >
                                <option value="">Pilih dari registry atau pakai fallback URL</option>
                                {targetAccounts.map((target) => (
                                  <option key={target.id} value={target.id}>
                                    {target.label} (@{target.username})
                                  </option>
                                ))}
                              </Select>
                            </label>
                            <label className="grid gap-2" htmlFor="target-url">
                              <span>Fallback Profile URL</span>
                              <Input
                                id="target-url"
                                name="target-url"
                                type="url"
                                value={targetUrl}
                                onChange={(event) => setTargetUrl(event.target.value)}
                                placeholder={`${activePlatformItem?.base_url || "https://example.com"}/...`}
                              />
                            </label>
                            <p className="status-text small">
                              Effective Target: {pipelineTargetUrl || "-"}
                            </p>
                          </>
                        )}
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Crawl Strategy</p>
                        {targetScope === "all_active_targets" ? (
                          <div className="briefing-note">
                            Crawl mode will be detected per target account during scheduled execution.
                          </div>
                        ) : (
                          <>
                            <div className="briefing-row">
                              <span>Detected mode</span>
                              <strong>{specificTargetCrawlMode}</strong>
                            </div>
                            <p className="status-text small">
                              Initial atau incremental bukan berdasarkan klik run pertama/kedua, tetapi
                              berdasarkan apakah target account sudah pernah dicrawl.
                            </p>
                            {!hasLastCrawledAtField ? (
                              <p className="status-text small">
                                `last_crawled_at` belum tersedia di response target account, jadi mode ini
                                masih estimasi di frontend.
                              </p>
                            ) : null}
                          </>
                        )}
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Advanced Limits</p>
                        <div className="pipeline-limit-grid">
                          <div className="pipeline-limit-block">
                            <p className="status-label">Initial Crawl</p>
                            <label className="grid gap-2" htmlFor="initial-max-scroll">
                              <span>max_scroll</span>
                              <Input
                                id="initial-max-scroll"
                                value={initialMaxScroll}
                                onChange={(event) => setInitialMaxScroll(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                            <label className="grid gap-2" htmlFor="initial-max-posts">
                              <span>max_posts</span>
                              <Input
                                id="initial-max-posts"
                                value={initialMaxPosts}
                                onChange={(event) => setInitialMaxPosts(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                            <label className="grid gap-2" htmlFor="initial-stop-after-nonew">
                              <span>stop_after_no_new_items</span>
                              <Input
                                id="initial-stop-after-nonew"
                                value={initialStopAfterNoNew}
                                onChange={(event) => setInitialStopAfterNoNew(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                          </div>
                          <div className="pipeline-limit-block">
                            <p className="status-label">Incremental Crawl</p>
                            <label className="grid gap-2" htmlFor="incremental-max-scroll">
                              <span>max_scroll</span>
                              <Input
                                id="incremental-max-scroll"
                                value={incrementalMaxScroll}
                                onChange={(event) => setIncrementalMaxScroll(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                            <label className="grid gap-2" htmlFor="incremental-max-posts">
                              <span>max_new_posts</span>
                              <Input
                                id="incremental-max-posts"
                                value={incrementalMaxNewPosts}
                                onChange={(event) => setIncrementalMaxNewPosts(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                            <label className="grid gap-2" htmlFor="incremental-stop-existing">
                              <span>stop_after_existing_items</span>
                              <Input
                                id="incremental-stop-existing"
                                value={incrementalStopAfterExisting}
                                onChange={(event) => setIncrementalStopAfterExisting(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                            <label className="grid gap-2" htmlFor="incremental-stop-after-nonew">
                              <span>stop_after_no_new_items</span>
                              <Input
                                id="incremental-stop-after-nonew"
                                value={incrementalStopAfterNoNew}
                                onChange={(event) => setIncrementalStopAfterNoNew(event.target.value)}
                                inputMode="numeric"
                              />
                            </label>
                          </div>
                        </div>
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Stage Config</p>
                        <label className="grid gap-2" htmlFor="job-discover-config">
                          <span>Job 1: Discover Profile Posts</span>
                          <span className="status-text small">Expected mode: instagram_profile_posts</span>
                          <Select
                            id="job-discover-config"
                            value={selectedDiscoverConfigId}
                            onChange={(event) => setSelectedDiscoverConfigId(event.target.value)}
                          >
                            <option value="">Pilih config discover</option>
                            {discoverConfigs.map((config) => (
                              <option key={config.id} value={config.id}>
                                {extractionConfigOptionLabel(config, discoverConfigs)}
                              </option>
                            ))}
                          </Select>
                        </label>
                        <label className="grid gap-2" htmlFor="job-caption-config">
                          <span>Job 2: Extract Post Detail / Caption</span>
                          <span className="status-text small">Expected mode: instagram_post_captions</span>
                          <Select
                            id="job-caption-config"
                            value={selectedCaptionConfigId}
                            onChange={(event) => setSelectedCaptionConfigId(event.target.value)}
                          >
                            <option value="">Pilih config caption</option>
                            {captionConfigs.map((config) => (
                              <option key={config.id} value={config.id}>
                                {extractionConfigOptionLabel(config, captionConfigs)}
                              </option>
                            ))}
                          </Select>
                        </label>
                        <label className="grid gap-2" htmlFor="job-comments-config">
                          <span>Job 3: Extract Post Comments</span>
                          <span className="status-text small">Expected mode: instagram_post_comments</span>
                          <Select
                            id="job-comments-config"
                            value={selectedCommentsConfigId}
                            onChange={(event) => setSelectedCommentsConfigId(event.target.value)}
                            disabled={!runCommentStage}
                          >
                            <option value="">Pilih config comments</option>
                            {commentConfigs.map((config) => (
                              <option key={config.id} value={config.id}>
                                {extractionConfigOptionLabel(config, commentConfigs)}
                              </option>
                            ))}
                          </Select>
                        </label>
                        <label className="flex items-center gap-3 rounded-2xl border border-[rgba(29,107,79,0.08)] bg-white/65 px-4 py-3">
                          <Checkbox
                            checked={runCommentStage}
                            onChange={(event) => setRunCommentStage(event.target.checked)}
                          />
                          <span>Aktifkan stage comments</span>
                        </label>
                        {runCommentStage && commentsConfig?.extraction_mode === "generic" ? (
                          <p className="status-warning">
                            Warning: Job 3 masih memakai config mode `generic`. Idealnya siapkan mode
                            khusus `instagram_post_comments` saat backend schema sudah mendukung.
                          </p>
                        ) : null}
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-dashed border-[rgba(29,107,79,0.18)] bg-[rgba(216,236,227,0.24)] p-4">
                        <p className="mini-label">Action</p>
                        <p className="status-text small">
                          Run Once dipakai untuk manual testing satu target. Auto Pipeline dipakai untuk
                          scheduler semua target aktif.
                        </p>
                        <div className="actions">
                          <Button
                            type="button"
                            disabled={isSubmitting}
                            onClick={() => void executeAction("discover-once")}
                          >
                            Run Discover Once
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            disabled={isSubmitting}
                            onClick={() => void executeAction("full-pipeline-once")}
                          >
                            Run Full Pipeline Once
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            disabled={isSubmitting}
                            onClick={() => void executeAction("start-auto")}
                          >
                            Start Auto Pipeline
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            disabled={isSubmitting}
                            onClick={() => void executeAction("stop-auto")}
                          >
                            Stop Auto Pipeline
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            disabled={isSubmitting}
                            onClick={() => void loadDashboard()}
                          >
                            Sync
                          </Button>
                        </div>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                <div className="pipeline-side-grid">
                  <Card className="briefing-panel">
                    <CardHeader className="panel-header">
                      <div>
                        <p className="mini-label">Pipeline Status</p>
                        <CardTitle>Scheduler and execution state</CardTitle>
                      </div>
                    </CardHeader>

                    <CardContent className="pt-0">
                      <div className="briefing-content">
                        <div className="briefing-row">
                          <span>Mode</span>
                          <strong className={`status-pill status-${effectivePipelineMode}`}>
                            {formatPipelineMode(effectivePipelineMode)}
                          </strong>
                        </div>
                        <div className="briefing-row">
                          <span>Started at</span>
                          <strong>{formatDate(pipelineStatus?.started_at || null)}</strong>
                        </div>
                        <div className="briefing-row">
                          <span>Last scheduled run</span>
                          <strong>{formatDate(pipelineStatus?.last_scheduled_run_at || null)}</strong>
                        </div>
                        <div className="briefing-row">
                          <span>Next scheduled run</span>
                          <strong>{formatDate(pipelineStatus?.next_scheduled_run_at || null)}</strong>
                        </div>
                        <div className="briefing-row">
                          <span>Interval</span>
                          <strong>{pipelineStatus?.interval_label || "every 3 hours (TODO backend)"}</strong>
                        </div>
                        <div className="briefing-note">
                          {pipelineStatus?.message ||
                            statusMessage ||
                            (pipelineApiUnavailable
                              ? "Endpoint pipeline status belum tersedia. Panel ini masih fallback ke data /jobs."
                              : "Belum ada status scheduler yang dikirim backend.")}
                        </div>
                      </div>
                    </CardContent>
                  </Card>

                  <Card className="briefing-panel">
                    <CardHeader className="panel-header">
                      <div>
                        <p className="mini-label">Stage Progress</p>
                        <CardTitle>Latest stage metrics</CardTitle>
                      </div>
                    </CardHeader>

                    <CardContent className="pt-0">
                      <div className="briefing-content">
                        <div className="briefing-note">
                          {selectedExecution?.source === "jobs-fallback"
                            ? "Detailed stage progress belum tersedia dari backend pipeline. Tabel di bawah masih memakai fallback dari /jobs."
                            : "Progress diambil dari latest execution bila endpoint pipeline tersedia."}
                        </div>
                        <div className="briefing-row">
                          <span>Job 1</span>
                          <strong>
                            found {selectedExecution?.stage_progress?.job_1?.found ?? "-"} | new{" "}
                            {selectedExecution?.stage_progress?.job_1?.new ?? "-"} | existing{" "}
                            {selectedExecution?.stage_progress?.job_1?.existing ?? "-"} | duration{" "}
                            {selectedExecution?.stage_progress?.job_1?.duration ?? "-"}
                          </strong>
                        </div>
                        <div className="briefing-row">
                          <span>Job 2</span>
                          <strong>
                            processed {selectedExecution?.stage_progress?.job_2?.processed ?? "-"} |
                            succeeded {selectedExecution?.stage_progress?.job_2?.succeeded ?? "-"} |
                            failed {selectedExecution?.stage_progress?.job_2?.failed ?? "-"} | duration{" "}
                            {selectedExecution?.stage_progress?.job_2?.duration ?? "-"}
                          </strong>
                        </div>
                        <div className="briefing-row">
                          <span>Job 3</span>
                          <strong>
                            processed {selectedExecution?.stage_progress?.job_3?.processed ?? "-"} |
                            comments {selectedExecution?.stage_progress?.job_3?.collected_comments ?? "-"} |
                            failed {selectedExecution?.stage_progress?.job_3?.failed ?? "-"} | duration{" "}
                            {selectedExecution?.stage_progress?.job_3?.duration ?? "-"}
                          </strong>
                        </div>
                      </div>
                    </CardContent>
                  </Card>

                  <Card className="briefing-panel">
                    <CardHeader className="panel-header">
                      <div>
                        <p className="mini-label">Latest Execution</p>
                        <CardTitle>Most recent or selected job</CardTitle>
                      </div>
                    </CardHeader>

                    <CardContent className="pt-0">
                      {selectedExecution ? (
                        <div className="briefing-content">
                          <div className="briefing-row">
                            <span>job_id</span>
                            <strong>{selectedExecution.job_id}</strong>
                          </div>
                          <div className="briefing-row">
                            <span>execution_type</span>
                            <strong>{selectedExecution.execution_type}</strong>
                          </div>
                          <div className="briefing-row">
                            <span>job_type</span>
                            <strong>{selectedExecution.job_type}</strong>
                          </div>
                          <div className="briefing-row">
                            <span>target_account</span>
                            <strong>{selectedExecution.target_account || "-"}</strong>
                          </div>
                          <div className="briefing-row">
                            <span>status</span>
                            <strong className={`status-pill status-${selectedExecution.status}`}>
                              {selectedExecution.status}
                            </strong>
                          </div>
                          <div className="briefing-row">
                            <span>started_at</span>
                            <strong>{formatDate(selectedExecution.started_at)}</strong>
                          </div>
                          <div className="briefing-row">
                            <span>finished_at</span>
                            <strong>{formatDate(selectedExecution.finished_at)}</strong>
                          </div>
                          <div className="briefing-row">
                            <span>duration</span>
                            <strong>
                              {selectedExecution.duration ||
                                formatDurationFromDates(
                                  selectedExecution.started_at,
                                  selectedExecution.finished_at,
                                )}
                            </strong>
                          </div>
                          <div className="briefing-note">
                            {selectedExecution.error_message || "Tidak ada error message."}
                          </div>
                        </div>
                      ) : (
                        <p className="empty-copy">Belum ada eksekusi yang tercatat.</p>
                      )}
                    </CardContent>
                  </Card>
                </div>
              </div>
            </section>

            <section className="mb-7">
              <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
                <div>
                  <p className="mini-label">Jobs</p>
                  <h3 className="m-0">Recent pipeline executions</h3>
                </div>
                <p className="section-copy">
                  Jika endpoint pipeline belum tersedia, tabel ini fallback ke endpoint `/jobs` yang
                  sudah ada.
                </p>
              </div>

              <Card>
                <CardHeader className="panel-header">
                  <div>
                    <p className="mini-label">Recent Jobs</p>
                    <CardTitle>Execution history</CardTitle>
                  </div>
                </CardHeader>

                <CardContent className="pt-0">
                  {recentJobRows.length ? (
                    <div className="table-wrap jobs-table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Time</th>
                            <th>Execution Type</th>
                            <th>Job Type</th>
                            <th>Target Account</th>
                            <th>Status</th>
                            <th>Found</th>
                            <th>New</th>
                            <th>Processed</th>
                            <th>Failed</th>
                            <th>Duration</th>
                            <th>Action</th>
                          </tr>
                        </thead>
                        <tbody>
                          {recentJobRows.map((job) => {
                            const progress = flattenStageProgress(job.stage_progress);
                            return (
                              <tr key={job.job_id}>
                                <td>{formatDate(job.started_at || job.finished_at)}</td>
                                <td>{job.execution_type}</td>
                                <td>{job.job_type}</td>
                                <td className="target-cell">{job.target_account || "-"}</td>
                                <td>
                                  <span className={`status-pill status-${job.status}`}>
                                    {job.status}
                                  </span>
                                </td>
                                <td>{job.found ?? progress.found ?? "-"}</td>
                                <td>{job.new ?? progress.new ?? "-"}</td>
                                <td>{job.processed ?? progress.processed ?? "-"}</td>
                                <td>{job.failed ?? progress.failed ?? "-"}</td>
                                <td>
                                  {job.duration ||
                                    formatDurationFromDates(job.started_at, job.finished_at)}
                                </td>
                                <td className="target-action-cell">
                                  <div className="table-actions">
                                    <button
                                      type="button"
                                      className="table-action-link"
                                      onClick={() => setSelectedExecutionJobId(job.job_id)}
                                    >
                                      View Detail
                                    </button>
                                    <button
                                      type="button"
                                      className="table-action-link"
                                      onClick={() => void handleRetryJob(job.job_id)}
                                    >
                                      Retry
                                    </button>
                                    <button
                                      type="button"
                                      className="table-action-link"
                                      onClick={() => void handleCopyError(job.error_message)}
                                    >
                                      Copy Error
                                    </button>
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="empty-copy">No jobs yet.</p>
                  )}
                </CardContent>
              </Card>
            </section>
          </>
        ) : activePage === "instagram-auth" ? (
          <section className="mb-7">
            <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
              <div>
                <p className="mini-label">Accounts</p>
                <h3 className="m-0">Multi-account session control</h3>
              </div>
              <p className="section-copy">
                Kelola login, session state, dan pemilihan account aktif untuk platform yang sedang dipakai.
              </p>
            </div>

            <PlatformAccountsPage
              accounts={accounts}
              platform={activePlatform}
              selectedAccountId={selectedAccountId}
              onSelectAccount={handleSelectAccount}
              onRefreshAccounts={loadDashboard}
            />
          </section>
        ) : activePage === "instagram-targets" ? (
          <section className="mb-7">
            <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
              <div>
                <p className="mini-label">Targets</p>
                <h3 className="m-0">Profile target registry</h3>
              </div>
              <p className="section-copy">
                Kelola daftar account target untuk platform aktif yang akan dipakai sebagai sumber dropdown di mode profile posts.
              </p>
            </div>

            <PlatformTargetAccountsPage
              platform={activePlatform}
              targets={targetAccounts}
              onRefreshTargets={loadDashboard}
            />
          </section>
        ) : (
          <section className="mb-7">
            <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
              <div>
                <p className="mini-label">Lab</p>
                <h3 className="m-0">Interactive scraping workspace</h3>
              </div>
              <p className="section-copy">
                Halaman ini khusus untuk eksperimen selector, pagination, dan preview hasil ekstraksi pada platform aktif.
              </p>
            </div>

            <PlatformLab
              accounts={accounts}
              platform={activePlatform}
              extractionConfigs={extractionConfigs}
              targets={targetAccounts}
              selectedAccountId={selectedAccountId}
              onSelectAccount={handleSelectAccount}
              onRefreshConfigs={loadDashboard}
            />
          </section>
        )}

        {error ? <p className="error-banner">{error}</p> : null}
      </main>
    </div>
  );
}
