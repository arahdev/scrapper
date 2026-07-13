import type {
  ExtractionJobDetailList,
  ExtractionConfig,
  PipelineExecutionSummary,
  PipelineStatus,
  PipelineStatusMode,
  PlatformName,
  SocialAccount,
  SocialPlatform,
  SocialTargetAccount,
  TargetScope,
  WorkerSessionStatus,
} from "../../../lib/api";
import {
  extractionConfigOptionLabel,
  flattenStageProgress,
  formatDate,
  formatDurationFromDates,
  formatPipelineMode,
  platformLabel,
  type RecentJobRow,
} from "../../../lib/app-helpers";
import { Button } from "../../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../../components/ui/card";
import { Checkbox } from "../../../components/ui/checkbox";
import { Input } from "../../../components/ui/input";
import { Select } from "../../../components/ui/select";

type ActionKind = "discover-once" | "full-pipeline-once" | "start-auto" | "stop-auto";

export type RunningJobsPageProps = {
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
  healthStatus: string | null;
  stats: {
    queued: number;
    running: number;
    failed: number;
  };
  selectedAccountId: string;
  validAccounts: SocialAccount[];
  onSelectAccount: (accountId: string) => Promise<void>;
  targetScope: TargetScope;
  onTargetScopeChange: (value: TargetScope) => void;
  activeTargetCount: number;
  selectedTargetAccountId: string;
  onSelectedTargetAccountChange: (value: string) => void;
  targetAccounts: SocialTargetAccount[];
  pipelineTargetUrl: string;
  specificTargetCrawlMode: string;
  hasLastCrawledAtField: boolean;
  maxScroll: string;
  onMaxScrollChange: (value: string) => void;
  stopAfterNoNew: string;
  onStopAfterNoNewChange: (value: string) => void;
  minDelay: string;
  onMinDelayChange: (value: string) => void;
  maxDelay: string;
  onMaxDelayChange: (value: string) => void;
  initialMaxPosts: string;
  onInitialMaxPostsChange: (value: string) => void;
  incrementalMaxPosts: string;
  onIncrementalMaxPostsChange: (value: string) => void;
  selectedDiscoverConfigId: string;
  onSelectedDiscoverConfigIdChange: (value: string) => void;
  discoverConfigs: ExtractionConfig[];
  selectedCaptionConfigId: string;
  onSelectedCaptionConfigIdChange: (value: string) => void;
  captionConfigs: ExtractionConfig[];
  selectedCommentsConfigId: string;
  onSelectedCommentsConfigIdChange: (value: string) => void;
  commentConfigs: ExtractionConfig[];
  runCommentStage: boolean;
  onRunCommentStageChange: (value: boolean) => void;
  isSubmitting: boolean;
  onExecuteAction: (action: ActionKind) => Promise<void>;
  onSync: () => Promise<void>;
  workerBrowserStatus: "online" | "stopped";
  workerRuntimeLabel: string;
  workerSessionBusy: boolean;
  onRefreshWorkerSession: () => Promise<void>;
  onRestartWorkerBrowserSession: () => Promise<void>;
  workerSession: WorkerSessionStatus | null;
  workerSessionApiUnavailable: boolean;
  effectivePipelineMode: PipelineStatusMode;
  pipelineStatus: PipelineStatus | null;
  statusMessage: string | null;
  pipelineApiUnavailable: boolean;
  selectedExecution: RecentJobRow | null;
  selectedExecutionJobs: ExtractionJobDetailList | null;
  recentJobRows: RecentJobRow[];
  isExecutionHistoryAutoRefreshing: boolean;
  onSelectExecutionJob: (jobId: string) => void;
  onSelectedExecutionJobsPageChange: (page: number) => void;
  onRetryJob: (jobId: string) => Promise<void>;
  onCopyError: (message: string | null) => Promise<void>;
};

export default function RunningJobsPage({
  activePlatform,
  platforms,
  healthStatus,
  stats,
  selectedAccountId,
  validAccounts,
  onSelectAccount,
  targetScope,
  onTargetScopeChange,
  activeTargetCount,
  selectedTargetAccountId,
  onSelectedTargetAccountChange,
  targetAccounts,
  pipelineTargetUrl,
  specificTargetCrawlMode,
  hasLastCrawledAtField,
  maxScroll,
  onMaxScrollChange,
  stopAfterNoNew,
  onStopAfterNoNewChange,
  minDelay,
  onMinDelayChange,
  maxDelay,
  onMaxDelayChange,
  initialMaxPosts,
  onInitialMaxPostsChange,
  incrementalMaxPosts,
  onIncrementalMaxPostsChange,
  selectedDiscoverConfigId,
  onSelectedDiscoverConfigIdChange,
  discoverConfigs,
  selectedCaptionConfigId,
  onSelectedCaptionConfigIdChange,
  captionConfigs,
  selectedCommentsConfigId,
  onSelectedCommentsConfigIdChange,
  commentConfigs,
  runCommentStage,
  onRunCommentStageChange,
  isSubmitting,
  onExecuteAction,
  onSync,
  workerBrowserStatus,
  workerRuntimeLabel,
  workerSessionBusy,
  onRefreshWorkerSession,
  onRestartWorkerBrowserSession,
  workerSession,
  workerSessionApiUnavailable,
  effectivePipelineMode,
  pipelineStatus,
  statusMessage,
  pipelineApiUnavailable,
  selectedExecution,
  selectedExecutionJobs,
  recentJobRows,
  isExecutionHistoryAutoRefreshing,
  onSelectExecutionJob,
  onSelectedExecutionJobsPageChange,
  onRetryJob,
  onCopyError,
}: RunningJobsPageProps) {
  const selectedJobId = selectedExecution?.job_id || "";

  function handleViewDetail(jobId: string) {
    onSelectExecutionJob(jobId);
    window.requestAnimationFrame(() => {
      document.getElementById("execution-detail-panel")?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
  }

  return (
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
              <span className="status-chip online">{healthStatus || "loading"}</span>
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
                      onChange={(event) => void onSelectAccount(event.target.value)}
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
                      onChange={(event) => onTargetScopeChange(event.target.value as TargetScope)}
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
                          onChange={(event) => onSelectedTargetAccountChange(event.target.value)}
                        >
                          <option value="">Pilih target account</option>
                          {targetAccounts.map((target) => (
                            <option key={target.id} value={String(target.id)}>
                              {target.label} (@{target.username})
                            </option>
                          ))}
                        </Select>
                      </label>
                      <p className="status-text small">Effective Target: {pipelineTargetUrl || "-"}</p>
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
                  <p className="mini-label">Crawl Controls</p>
                  <div className="pipeline-limit-grid">
                    <div className="pipeline-limit-block">
                      <p className="status-label">Global</p>
                      <label className="grid gap-2" htmlFor="global-max-scroll">
                        <span>max_scroll</span>
                        <Input
                          id="global-max-scroll"
                          value={maxScroll}
                          onChange={(event) => onMaxScrollChange(event.target.value)}
                          inputMode="numeric"
                        />
                      </label>
                      <label className="grid gap-2" htmlFor="global-stop-after-nonew">
                        <span>stop_after_no_new_items</span>
                        <Input
                          id="global-stop-after-nonew"
                          value={stopAfterNoNew}
                          onChange={(event) => onStopAfterNoNewChange(event.target.value)}
                          inputMode="numeric"
                        />
                      </label>
                    </div>
                    <div className="pipeline-limit-block">
                      <p className="status-label">Delay</p>
                      <label className="grid gap-2" htmlFor="global-min-delay">
                        <span>min_delay</span>
                        <Input
                          id="global-min-delay"
                          value={minDelay}
                          onChange={(event) => onMinDelayChange(event.target.value)}
                          inputMode="numeric"
                        />
                      </label>
                      <label className="grid gap-2" htmlFor="global-max-delay">
                        <span>max_delay</span>
                        <Input
                          id="global-max-delay"
                          value={maxDelay}
                          onChange={(event) => onMaxDelayChange(event.target.value)}
                          inputMode="numeric"
                        />
                      </label>
                    </div>
                  </div>
                </div>

                <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                  <p className="mini-label">Advanced Limits</p>
                  <div className="pipeline-limit-grid">
                    <div className="pipeline-limit-block">
                      <p className="status-label">Initial Crawl</p>
                      <label className="grid gap-2" htmlFor="initial-max-posts">
                        <span>max_posts</span>
                        <Input
                          id="initial-max-posts"
                          value={initialMaxPosts}
                          onChange={(event) => onInitialMaxPostsChange(event.target.value)}
                          inputMode="numeric"
                        />
                      </label>
                    </div>
                    <div className="pipeline-limit-block">
                      <p className="status-label">Incremental Crawl</p>
                      <label className="grid gap-2" htmlFor="incremental-max-posts">
                        <span>max_posts</span>
                        <Input
                          id="incremental-max-posts"
                          value={incrementalMaxPosts}
                          onChange={(event) => onIncrementalMaxPostsChange(event.target.value)}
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
                    <span className="status-text small">Expected mode: post</span>
                    <Select
                      id="job-discover-config"
                      value={selectedDiscoverConfigId}
                      onChange={(event) => onSelectedDiscoverConfigIdChange(event.target.value)}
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
                    <span className="status-text small">Expected mode: caption</span>
                    <Select
                      id="job-caption-config"
                      value={selectedCaptionConfigId}
                      onChange={(event) => onSelectedCaptionConfigIdChange(event.target.value)}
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
                    <span className="status-text small">Expected mode: comment</span>
                    <Select
                      id="job-comments-config"
                      value={selectedCommentsConfigId}
                      onChange={(event) => onSelectedCommentsConfigIdChange(event.target.value)}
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
                      onChange={(event) => onRunCommentStageChange(event.target.checked)}
                    />
                    <span>Aktifkan stage comments</span>
                  </label>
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
                      onClick={() => void onExecuteAction("discover-once")}
                    >
                      Run Discover Once
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={isSubmitting}
                      onClick={() => void onExecuteAction("full-pipeline-once")}
                    >
                      Run Full Pipeline Once
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={isSubmitting}
                      onClick={() => void onExecuteAction("start-auto")}
                    >
                      Start Auto Pipeline
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={isSubmitting}
                      onClick={() => void onExecuteAction("stop-auto")}
                    >
                      Stop Auto Pipeline
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={isSubmitting}
                      onClick={() => void onSync()}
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
                  <p className="mini-label">Worker Session</p>
                  <CardTitle>Chromium and session monitor</CardTitle>
                </div>
                <span className={`status-chip ${workerBrowserStatus === "online" ? "online" : ""}`}>
                  {workerRuntimeLabel}
                </span>
              </CardHeader>

              <CardContent className="pt-0">
                <div className="briefing-content">
                  <div className="actions">
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={workerSessionBusy}
                      onClick={() => void onRefreshWorkerSession()}
                    >
                      Refresh Session
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={workerSessionBusy || !selectedAccountId}
                      onClick={() => void onRestartWorkerBrowserSession()}
                    >
                      Restart Browser
                    </Button>
                  </div>
                  <div className="briefing-row">
                    <span>Worker state</span>
                    <strong>
                      {workerSession?.worker_busy ? "busy" : "idle"}
                      {workerSession && workerSession.worker_queue_depth > 1
                        ? ` | queued ${workerSession.worker_queued_tasks}`
                        : ""}
                    </strong>
                  </div>
                  <div className="briefing-row">
                    <span>Current action</span>
                    <strong>{workerSession?.worker_current_action || "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Action started</span>
                    <strong>{formatDate(workerSession?.worker_action_started_at || null)}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Last completed</span>
                    <strong>{formatDate(workerSession?.worker_last_completed_at || null)}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Last worker error</span>
                    <strong>{workerSession?.worker_last_error || "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Browser</span>
                    <strong>{workerSession?.has_browser ? "Open" : "Closed"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Context</span>
                    <strong>{workerSession?.has_context ? "Ready" : "None"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Page</span>
                    <strong>{workerSession?.has_page ? "Attached" : "None"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Headless</span>
                    <strong>{workerSession ? String(workerSession.headless) : "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Extraction mode</span>
                    <strong>{workerSession?.extraction_mode || "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Candidate count</span>
                    <strong>{workerSession?.candidate_count ?? "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Storage state</span>
                    <strong>{workerSession?.storage_state_path || "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>URL</span>
                    <strong>{workerSession?.url || "-"}</strong>
                  </div>
                  <div className="briefing-row">
                    <span>Title</span>
                    <strong>{workerSession?.title || "-"}</strong>
                  </div>
                  <div className="briefing-note">
                    {workerSessionApiUnavailable
                      ? "Worker session monitor belum tersedia atau worker sedang tidak bisa dijangkau."
                      : "Panel ini hanya untuk observability operasional. Debug interaktif tetap dilakukan di Instagram Lab."}
                  </div>
                </div>
              </CardContent>
            </Card>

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

            <Card className="briefing-panel" id="execution-detail-panel">
              <CardHeader className="panel-header">
                <div>
                  <p className="mini-label">Extraction Jobs</p>
                  <CardTitle>social_extraction_jobs detail</CardTitle>
                </div>
              </CardHeader>

              <CardContent className="pt-0">
                {selectedExecutionJobs?.items.length ? (
                  <>
                    <div className="briefing-note">
                      Menampilkan detail langsung dari tabel `social_extraction_jobs`, 10 data per halaman.
                    </div>
                    <div className="table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Job Type</th>
                            <th>Status</th>
                            <th>Started At</th>
                            <th>Finished At</th>
                            <th>Duration</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedExecutionJobs.items.map((job) => (
                            <tr key={job.job_id}>
                              <td>{job.job_type}</td>
                              <td>
                                <span className={`status-pill status-${job.status}`}>{job.status}</span>
                              </td>
                              <td>{formatDate(job.started_at)}</td>
                              <td>{formatDate(job.finished_at)}</td>
                              <td>{job.duration || formatDurationFromDates(job.started_at, job.finished_at)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div className="pagination-row">
                      <span>
                        Page {selectedExecutionJobs.page} / {selectedExecutionJobs.total_pages || 1} • Total{" "}
                        {selectedExecutionJobs.total_items} data
                      </span>
                      <div className="pagination-actions">
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={selectedExecutionJobs.page <= 1}
                          onClick={() => onSelectedExecutionJobsPageChange(selectedExecutionJobs.page - 1)}
                        >
                          Prev
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={
                            selectedExecutionJobs.total_pages <= 1 ||
                            selectedExecutionJobs.page >= selectedExecutionJobs.total_pages
                          }
                          onClick={() => onSelectedExecutionJobsPageChange(selectedExecutionJobs.page + 1)}
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  </>
                ) : (
                  <p className="empty-copy">
                    Belum ada detail `social_extraction_jobs` untuk pipeline job ini. Untuk data lama,
                    relasi ini memang belum tersimpan.
                  </p>
                )}
              </CardContent>
            </Card>

            <Card className="briefing-panel">
              <CardHeader className="panel-header">
                <div>
                  <p className="mini-label">Latest Execution</p>
                  <CardTitle>Selected job detail</CardTitle>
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
                      {selectedExecution.source === "pipeline"
                        ? "Detail ini berasal dari social_pipeline_executions berdasarkan job_id yang dipilih."
                        : "Detail ini masih fallback dari /jobs, karena detail pipeline belum ditemukan untuk job ini."}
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
            {isExecutionHistoryAutoRefreshing ? (
              <span className="status-chip online">Auto refresh active</span>
            ) : null}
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
                        <tr
                          key={job.job_id}
                          className={selectedJobId === job.job_id ? "data-row-selected" : undefined}
                        >
                          <td>{formatDate(job.started_at || job.finished_at)}</td>
                          <td>{job.execution_type}</td>
                          <td>{job.job_type}</td>
                          <td className="target-cell">{job.target_account || "-"}</td>
                          <td>
                            <span className={`status-pill status-${job.status}`}>{job.status}</span>
                          </td>
                          <td>{job.found ?? progress.found ?? "-"}</td>
                          <td>{job.new ?? progress.new ?? "-"}</td>
                          <td>{job.processed ?? progress.processed ?? "-"}</td>
                          <td>{job.failed ?? progress.failed ?? "-"}</td>
                          <td>{job.duration || formatDurationFromDates(job.started_at, job.finished_at)}</td>
                          <td className="target-action-cell">
                            <div className="table-actions">
                              <button
                                type="button"
                                className="table-action-link"
                                onClick={() => handleViewDetail(job.job_id)}
                              >
                                {selectedJobId === job.job_id ? "Viewing Detail" : "View Detail"}
                              </button>
                              <button
                                type="button"
                                className="table-action-link"
                                onClick={() => void onRetryJob(job.job_id)}
                              >
                                Retry
                              </button>
                              <button
                                type="button"
                                className="table-action-link"
                                onClick={() => void onCopyError(job.error_message)}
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
  );
}
