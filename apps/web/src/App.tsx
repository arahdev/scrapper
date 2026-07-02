import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  createPlatformJob,
  fetchHealth,
  fetchJobs,
  type ExtractionMode,
  listSocialPlatforms,
  type PlatformName,
  listPlatformAccounts,
  listExtractionConfigs,
  listPlatformTargetAccounts,
  selectPlatformAccount,
  type SocialAccount,
  type ExtractionConfig,
  type SocialPlatform,
  type SocialTargetAccount,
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

function extractionModeLabel(mode: ExtractionMode) {
  if (mode === "instagram_profile_posts") {
    return "Instagram Profile Posts";
  }
  if (mode === "instagram_post_captions") {
    return "Instagram Post Captions";
  }
  return "Generic";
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
  const [selectedTargetAccountId, setSelectedTargetAccountId] = useState("");
  const [selectedDiscoverConfigId, setSelectedDiscoverConfigId] = useState("");
  const [selectedCaptionConfigId, setSelectedCaptionConfigId] = useState("");
  const [selectedCommentsConfigId, setSelectedCommentsConfigId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [targetUrl, setTargetUrl] = useState("https://www.instagram.com/");
  const [maxPosts, setMaxPosts] = useState("24");
  const [maxComments, setMaxComments] = useState("200");
  const [runCommentStage, setRunCommentStage] = useState(true);
  const [continueOnStageFailure, setContinueOnStageFailure] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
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
    if (selectedDiscoverConfigId && discoverConfigs.some((config) => config.id === selectedDiscoverConfigId)) {
      return;
    }
    setSelectedDiscoverConfigId(discoverConfigs[0]?.id || "");
  }, [discoverConfigs, selectedDiscoverConfigId]);

  useEffect(() => {
    if (selectedCaptionConfigId && captionConfigs.some((config) => config.id === selectedCaptionConfigId)) {
      return;
    }
    setSelectedCaptionConfigId(captionConfigs[0]?.id || "");
  }, [captionConfigs, selectedCaptionConfigId]);

  useEffect(() => {
    if (selectedCommentsConfigId && commentConfigs.some((config) => config.id === selectedCommentsConfigId)) {
      return;
    }
    setSelectedCommentsConfigId(commentConfigs[0]?.id || "");
  }, [commentConfigs, selectedCommentsConfigId]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    try {
      if (!selectedAccountId) {
        throw new Error(
          `Pilih account ${platformLabel(activePlatform, platforms)} sebelum menjalankan worker.`,
        );
      }
      await handleSelectAccount(selectedAccountId);
      await createPlatformJob(
        activePlatform,
        selectedAccountId,
        pipelineTargetUrl,
        "instagram_profile_posts",
        selectedDiscoverConfigId || undefined,
      );
      await loadDashboard();
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : String(submitError));
    } finally {
      setIsSubmitting(false);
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

  const visibleJobs = jobs.filter((job) => job.service === activePlatform);

  const stats = useMemo(() => {
    const queued = visibleJobs.filter((job) => job.status === "queued").length;
    const running = visibleJobs.filter((job) => job.status === "running").length;
    const succeeded = visibleJobs.filter((job) => job.status === "succeeded").length;
    const failed = visibleJobs.filter((job) => job.status === "failed").length;

    return { queued, running, succeeded, failed };
  }, [visibleJobs]);

  const latestJob = visibleJobs[0] ?? null;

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
                  Halaman ini fokus ke job execution, health API, dan riwayat hasil run worker.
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
                    <p className="metric-label">Succeeded</p>
                    <p className="metric-value">{stats.succeeded}</p>
                    <p className="metric-foot">Run berhasil</p>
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
                      <CardTitle>{platformLabel(activePlatform, platforms)} Pipeline Planner</CardTitle>
                    </div>
                    <span className="status-chip online">
                      {health?.status || "loading"}
                    </span>
                  </CardHeader>

                  <CardContent className="pt-0">
                    <form className="job-form" onSubmit={handleSubmit}>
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

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Target Source</p>
                        <label className="grid gap-2" htmlFor="job-target-account">
                          <span>Registered Target Account</span>
                          <Select
                            id="job-target-account"
                            value={selectedTargetAccountId}
                            onChange={(event) => setSelectedTargetAccountId(event.target.value)}
                          >
                            <option value="">Manual URL</option>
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
                            required={!selectedTargetAccountId}
                          />
                        </label>
                        <p className="status-text small">
                          Effective target: {pipelineTargetUrl || "-"}
                        </p>
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Stage Configurations</p>
                        <label className="grid gap-2" htmlFor="job-discover-config">
                          <span>Job 1: Discover Profile Posts</span>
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
                          <Select
                            id="job-comments-config"
                            value={selectedCommentsConfigId}
                            onChange={(event) => setSelectedCommentsConfigId(event.target.value)}
                          >
                            <option value="">Pilih config comments</option>
                            {commentConfigs.map((config) => (
                              <option key={config.id} value={config.id}>
                                {extractionConfigOptionLabel(config, commentConfigs)}
                              </option>
                            ))}
                          </Select>
                        </label>
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-[rgba(29,107,79,0.1)] bg-[rgba(255,255,255,0.68)] p-4">
                        <p className="mini-label">Execution Variables</p>
                        <div className="grid gap-3 sm:grid-cols-2">
                          <label className="grid gap-2" htmlFor="job-max-posts">
                            <span>Max Posts to Discover</span>
                            <Input
                              id="job-max-posts"
                              value={maxPosts}
                              onChange={(event) => setMaxPosts(event.target.value)}
                              inputMode="numeric"
                            />
                          </label>
                          <label className="grid gap-2" htmlFor="job-max-comments">
                            <span>Max Comments per Post</span>
                            <Input
                              id="job-max-comments"
                              value={maxComments}
                              onChange={(event) => setMaxComments(event.target.value)}
                              inputMode="numeric"
                            />
                          </label>
                        </div>
                        <label className="flex items-center gap-3 rounded-2xl border border-[rgba(29,107,79,0.08)] bg-white/65 px-4 py-3">
                          <Checkbox
                            checked={runCommentStage}
                            onChange={(event) => setRunCommentStage(event.target.checked)}
                          />
                          <span>Aktifkan stage comments</span>
                        </label>
                        <label className="flex items-center gap-3 rounded-2xl border border-[rgba(29,107,79,0.08)] bg-white/65 px-4 py-3">
                          <Checkbox
                            checked={continueOnStageFailure}
                            onChange={(event) => setContinueOnStageFailure(event.target.checked)}
                          />
                          <span>Lanjutkan stage berikutnya walau stage sebelumnya gagal</span>
                        </label>
                      </div>

                      <div className="grid gap-3 rounded-[22px] border border-dashed border-[rgba(29,107,79,0.18)] bg-[rgba(216,236,227,0.24)] p-4">
                        <p className="mini-label">Planned Execution</p>
                        <p className="status-text small">
                          Job 1 memakai mode <strong>instagram_profile_posts</strong>, Job 2 memakai{" "}
                          <strong>instagram_post_captions</strong>, dan Job 3 memakai{" "}
                          <strong>generic</strong>.
                        </p>
                        <p className="status-text small">
                          Backend orchestration multi-stage belum diaktifkan. Tombol utama saat ini menjalankan
                          job discover terlebih dulu dengan konfigurasi Job 1.
                        </p>
                      </div>

                      <label className="grid gap-2" htmlFor="job-discover-config-legacy" hidden>
                        <span>Legacy Extraction Config</span>
                        <Select
                          id="job-discover-config-legacy"
                          value={selectedDiscoverConfigId}
                          onChange={(event) => setSelectedDiscoverConfigId(event.target.value)}
                        >
                          <option value="">Tanpa config tersimpan</option>
                        </Select>
                      </label>
                      <div className="actions">
                        <Button type="submit" disabled={isSubmitting}>
                          {isSubmitting ? "Running..." : "Run Discover Job"}
                        </Button>
                        <Button type="button" variant="secondary" disabled>
                          Run Full Pipeline
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          onClick={() => void loadDashboard()}
                        >
                          Sync
                        </Button>
                      </div>
                    </form>
                  </CardContent>
                </Card>

                <Card className="briefing-panel">
                  <CardHeader className="panel-header">
                    <div>
                      <p className="mini-label">Briefing</p>
                      <CardTitle>Latest execution</CardTitle>
                    </div>
                  </CardHeader>

                  <CardContent className="pt-0">
                    {latestJob ? (
                      <div className="briefing-content">
                        <div className="briefing-row">
                          <span>Status</span>
                          <strong className={`status-pill status-${latestJob.status}`}>
                            {latestJob.status}
                          </strong>
                        </div>
                        <div className="briefing-row">
                          <span>Target</span>
                          <strong>{latestJob.target_url}</strong>
                        </div>
                        <div className="briefing-row">
                          <span>Mode</span>
                          <strong>{extractionModeLabel(latestJob.extraction_mode)}</strong>
                        </div>
                        <div className="briefing-row">
                          <span>Pipeline Plan</span>
                          <strong>
                            {selectedDiscoverConfigId ? "J1 siap" : "J1 belum"}
                            {" / "}
                            {selectedCaptionConfigId ? "J2 siap" : "J2 belum"}
                            {" / "}
                            {runCommentStage
                              ? selectedCommentsConfigId
                                ? "J3 siap"
                                : "J3 belum"
                              : "J3 off"}
                          </strong>
                        </div>
                        <div className="briefing-row">
                          <span>Updated</span>
                          <strong>{formatDate(latestJob.updated_at || latestJob.created_at)}</strong>
                        </div>
                        <div className="briefing-note">
                          {latestJob.error
                            ? latestJob.error
                            : latestJob.result
                              ? `${latestJob.result.title || "Untitled"} | kandidat ${latestJob.result.candidate_count ?? 0} | rows ${latestJob.result.extracted_row_count ?? 0}`
                              : "Belum ada payload hasil."}
                        </div>
                      </div>
                    ) : (
                      <p className="empty-copy">Belum ada eksekusi yang tercatat.</p>
                    )}
                  </CardContent>
                </Card>
              </div>
            </section>

            <section className="mb-7">
              <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
                <div>
                  <p className="mini-label">Jobs</p>
                  <h3 className="m-0">Execution history</h3>
                </div>
                <p className="section-copy">
                  Ringkasan run dari API sebelum dipersist ke PostgreSQL.
                </p>
              </div>

              <Card>
                <CardHeader className="panel-header">
                  <div>
                    <p className="mini-label">Recent Jobs</p>
                    <CardTitle>Worker activity log</CardTitle>
                  </div>
                </CardHeader>

                <CardContent className="pt-0">
                  {visibleJobs.length ? (
                    <div className="table-wrap jobs-table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Service</th>
                            <th>Status</th>
                            <th>Target</th>
                            <th>Mode</th>
                            <th>Updated</th>
                            <th>Result</th>
                          </tr>
                        </thead>
                        <tbody>
                          {visibleJobs.map((job) => (
                            <tr key={job.job_id}>
                              <td>{job.service}</td>
                              <td>
                                <span className={`status-pill status-${job.status}`}>
                                  {job.status}
                                </span>
                              </td>
                              <td className="target-cell">{job.target_url}</td>
                              <td>{extractionModeLabel(job.extraction_mode)}</td>
                              <td>{formatDate(job.updated_at || job.created_at)}</td>
                              <td>
                                {job.error ? (
                                  <span className="status-failed">{job.error}</span>
                                ) : job.result ? (
                                  <span>
                                    {job.result.title || "Untitled"} | kandidat{" "}
                                    {job.result.candidate_count ?? 0} | rows{" "}
                                    {job.result.extracted_row_count ?? 0}
                                  </span>
                                ) : (
                                  <span className="status-muted">No result yet</span>
                                )}
                              </td>
                            </tr>
                          ))}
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
