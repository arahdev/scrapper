import { useEffect, useMemo, useRef, useState } from "react";
import {
  fetchHealth,
  fetchJobs,
  type AuthUser,
  type ExtractionMode,
  getLatestExecution,
  getPlatformLabStatus,
  getPipelineStatus,
  getRecentJobs,
  listUsers,
  listSocialPlatforms,
  type PlatformName,
  listPlatformAccounts,
  listExtractionConfigs,
  listPlatformTargetAccounts,
  retryJob,
  restartPlatformLabBrowser,
  selectPlatformAccount,
  startAutoPipeline,
  stopAutoPipeline,
  type SocialAccount,
  type ExtractionConfig,
  type PipelineActionPayload,
  type PipelineExecutionSummary,
  type PipelineStatus,
  type PipelineStatusMode,
  type SocialPlatform,
  type SocialTargetAccount,
  type TargetScope,
  type WorkerSessionStatus,
  runDiscoverOnce,
  runFullPipelineOnce,
} from "./lib/api";
import {
  fallbackExecutionFromJob,
  isPositiveInteger,
  isPositiveNumber,
  pageTitle,
  platformLabel,
  type JobSummary,
  type RecentJobRow,
} from "./lib/app-helpers";
import { usePlatformBootstrap } from "./app/hooks/usePlatformBootstrap";
import { useAuthSession } from "./features/auth/hooks/useAuthSession";
import LoginPage from "./features/auth/pages/LoginPage";
import PlatformLabPage from "./features/lab/pages/PlatformLabPage";
import RunningJobsPage from "./features/pipeline/pages/RunningJobsPage";
import PlatformAccountsPage from "./features/platform-accounts/pages/PlatformAccountsPage";
import PlatformTargetAccountsPage from "./features/targets/pages/PlatformTargetAccountsPage";
import UserManagementPage from "./features/user-management/pages/UserManagementPage";
import { Button } from "./components/ui/button";
import { Card, CardContent } from "./components/ui/card";
import { Select } from "./components/ui/select";

type HealthState = {
  status: string;
  environment: string;
};

type WorkerSessionState = WorkerSessionStatus;

type ActionKind = "discover-once" | "full-pipeline-once" | "start-auto" | "stop-auto";
const ACTIVE_EXECUTION_STATUSES = new Set(["pending", "queued", "running"]);
const ACTIVE_AUTO_REFRESH_INTERVAL_MS = 30000;
const IDLE_AUTO_REFRESH_INTERVAL_MS = 60000;

const INITIAL_LIMIT_DEFAULTS = {
  max_posts: 300,
} as const;

const INCREMENTAL_LIMIT_DEFAULTS = {
  max_posts: 30,
} as const;

const CRAWL_SETTINGS_DEFAULTS = {
  max_scroll: 50,
  stop_after_no_new_items: 5,
  min_delay: 10.0,
  max_delay: 20.0,
} as const;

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
  const [platforms, setPlatforms] = useState<SocialPlatform[]>([]);
  const [users, setUsers] = useState<AuthUser[]>([]);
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
  const [pipelineStatus, setPipelineStatus] = useState<PipelineStatus | null>(null);
  const [latestExecution, setLatestExecution] = useState<PipelineExecutionSummary | null>(null);
  const [recentExecutions, setRecentExecutions] = useState<PipelineExecutionSummary[]>([]);
  const [pipelineApiUnavailable, setPipelineApiUnavailable] = useState(false);
  const [workerSession, setWorkerSession] = useState<WorkerSessionState | null>(null);
  const [workerSessionApiUnavailable, setWorkerSessionApiUnavailable] = useState(false);
  const [workerSessionBusy, setWorkerSessionBusy] = useState(false);
  const [selectedExecutionJobId, setSelectedExecutionJobId] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const isAutoRefreshingRef = useRef(false);
  const validAccounts = accounts.filter((account) => account.session_status === "VALID");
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
    targetAccounts.find((target) => String(target.id) === selectedTargetAccountId) || null;
  const pipelineTargetUrl = selectedTargetAccount?.target_url || "";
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
      const dashboardPromise = Promise.all([
        fetchHealth(),
        fetchJobs(),
        listSocialPlatforms(),
        listUsers(),
        listPlatformAccounts(activePlatform),
        listPlatformTargetAccounts(activePlatform),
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
        usersResponse,
        accountsResponse,
        targetAccountsResponse,
        extractionConfigsResponse,
      ] = dashboardResponse.value;
      setHealth(healthResponse);
      setJobs(jobsResponse.items);
      setPlatforms(platformsResponse.items);
      setUsers(usersResponse.items);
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
        if (
          current &&
          targetAccountsResponse.items.some((item) => String(item.id) === current)
        ) {
          return current;
        }
        return targetAccountsResponse.items[0]
          ? String(targetAccountsResponse.items[0].id)
          : "";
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
        targetScope === "specific_target" && selectedTargetAccountId
          ? Number(selectedTargetAccountId)
          : null,
      crawl_settings: {
        max_scroll: Number(maxScroll),
        stop_after_no_new_items: Number(stopAfterNoNew),
        min_delay: Number(minDelay),
        max_delay: Number(maxDelay),
      },
      initial_limits: {
        max_posts: Number(initialMaxPosts),
      },
      incremental_limits: {
        max_posts: Number(incrementalMaxPosts),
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

    const integerInputs = [
      { label: "max_scroll", value: maxScroll },
      { label: "stop_after_no_new_items", value: stopAfterNoNew },
      { label: "Initial max_posts", value: initialMaxPosts },
      { label: "Incremental max_posts", value: incrementalMaxPosts },
    ];
    const invalidInput = integerInputs.find((item) => !isPositiveInteger(item.value));
    if (invalidInput) {
      throw new Error(`${invalidInput.label} harus angka lebih dari 0.`);
    }
    const delayInputs = [
      { label: "jeda min", value: minDelay },
      { label: "jeda max", value: maxDelay },
    ];
    const invalidDelayInput = delayInputs.find((item) => !isPositiveNumber(item.value));
    if (invalidDelayInput) {
      throw new Error(`${invalidDelayInput.label} harus angka lebih dari 0.`);
    }
    if (Number(maxDelay) < Number(minDelay)) {
      throw new Error("jeda max harus lebih besar atau sama dengan jeda min.");
    }

    if (action === "discover-once" || action === "full-pipeline-once") {
      if (targetScope !== "specific_target") {
        throw new Error("Run Once dipakai untuk Specific Target agar manual testing lebih jelas.");
      }
      if (!selectedTargetAccountId) {
        throw new Error("Pilih registered target account untuk Run Once.");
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
        const requestPromise = runDiscoverOnce(payload);
        window.setTimeout(() => {
          void loadPipelineWorkspace();
        }, 750);
        await requestPromise;
        setStatusMessage("Run Discover Once telah dikirim ke backend API.");
      } else if (action === "full-pipeline-once") {
        const summary = await runFullPipelineOnce(payload);
        setSelectedExecutionJobId(summary.job_id);
        setLatestExecution(summary);
        setRecentExecutions((current) => {
          const next = [summary, ...current.filter((item) => item.job_id !== summary.job_id)];
          return next.slice(0, 100);
        });
        setStatusMessage("Run Full Pipeline Once sudah masuk queue backend dan sedang berjalan.");
      } else if (action === "start-auto") {
        await startAutoPipeline({
          ...payload,
          target_scope: "all_active_targets",
          target_account_id: null,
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
  const isExecutionHistoryAutoRefreshing =
    activePage === "running-jobs";
  const executionHistoryAutoRefreshIntervalMs =
    hasActiveProcess || isSubmitting
      ? ACTIVE_AUTO_REFRESH_INTERVAL_MS
      : IDLE_AUTO_REFRESH_INTERVAL_MS;
  const workerBrowserStatus = workerSession?.has_browser ? "online" : "stopped";
  const workerRuntimeLabel = workerSession?.has_browser
    ? workerSession.worker_busy
      ? "Busy"
      : workerSession.has_page
      ? "Busy"
      : "Idle"
    : "Stopped";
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
              <Button variant="secondary" type="button" onClick={() => void loadDashboard()}>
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
            onSync={loadDashboard}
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
            onRefreshUsers={loadDashboard}
          />
        ) : activePage === "instagram-auth" ? (
          <PlatformAccountsPage
            accounts={accounts}
            platform={activePlatform}
            selectedAccountId={selectedAccountId}
            onSelectAccount={handleSelectAccount}
            onRefreshAccounts={loadDashboard}
          />
        ) : activePage === "instagram-targets" ? (
          <PlatformTargetAccountsPage
            platform={activePlatform}
            targets={targetAccounts}
            onRefreshTargets={loadDashboard}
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
            onRefreshConfigs={loadDashboard}
          />
        )}

        {error ? <p className="error-banner">{error}</p> : null}
      </main>
    </div>
  );
}
