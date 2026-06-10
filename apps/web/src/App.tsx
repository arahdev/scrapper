import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  createInstagramJob,
  fetchHealth,
  fetchJobs,
  type ExtractionMode,
  listInstagramAccounts,
  listInstagramExtractionConfigs,
  listInstagramTargetAccounts,
  selectInstagramAccount,
  type InstagramAccount,
  type InstagramExtractionConfig,
  type InstagramTargetAccount,
} from "./lib/api";
import InstagramAuthPage from "./components/InstagramAuthPage";
import InstagramLab from "./components/InstagramLab";
import InstagramTargetAccountsPage from "./components/InstagramTargetAccountsPage";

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

export default function App() {
  const [activePage, setActivePage] = useState<PageId>("running-jobs");
  const [health, setHealth] = useState<HealthState | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [accounts, setAccounts] = useState<InstagramAccount[]>([]);
  const [targetAccounts, setTargetAccounts] = useState<InstagramTargetAccount[]>([]);
  const [extractionConfigs, setExtractionConfigs] = useState<InstagramExtractionConfig[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [selectedExtractionConfigId, setSelectedExtractionConfigId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [targetUrl, setTargetUrl] = useState("https://www.instagram.com/");
  const [extractionMode, setExtractionMode] = useState<ExtractionMode>("generic");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const validAccounts = accounts.filter((account) => account.session_status === "VALID");

  async function loadDashboard() {
    try {
      const [
        healthResponse,
        jobsResponse,
        accountsResponse,
        targetAccountsResponse,
        extractionConfigsResponse,
      ] = await Promise.all([
        fetchHealth(),
        fetchJobs(),
        listInstagramAccounts(),
        listInstagramTargetAccounts(),
        listInstagramExtractionConfigs(),
      ]);
      setHealth(healthResponse);
      setJobs(jobsResponse.items);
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
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : String(loadError));
    }
  }

  useEffect(() => {
    void loadDashboard();
  }, []);

  useEffect(() => {
    if (
      selectedExtractionConfigId &&
      extractionConfigs.some(
        (config) =>
          config.id === selectedExtractionConfigId &&
          config.extraction_mode === extractionMode,
      )
    ) {
      return;
    }
    setSelectedExtractionConfigId("");
  }, [extractionConfigs, extractionMode, selectedExtractionConfigId]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    try {
      if (!selectedAccountId) {
        throw new Error("Pilih account Instagram sebelum menjalankan worker.");
      }
      await handleSelectAccount(selectedAccountId);
      await createInstagramJob(
        selectedAccountId,
        targetUrl,
        extractionMode,
        selectedExtractionConfigId || undefined,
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
    await selectInstagramAccount(accountId);
    setSelectedAccountId(accountId);
  }

  const stats = useMemo(() => {
    const queued = jobs.filter((job) => job.status === "queued").length;
    const running = jobs.filter((job) => job.status === "running").length;
    const succeeded = jobs.filter((job) => job.status === "succeeded").length;
    const failed = jobs.filter((job) => job.status === "failed").length;

    return { queued, running, succeeded, failed };
  }, [jobs]);

  const latestJob = jobs[0] ?? null;

  return (
    <div className="dashboard-shell">
      <aside className="sidebar-frame">
        <div className="sidebar-brand">
          <p className="eyebrow">KawalData</p>
          <h1>Ops Console</h1>
          <p className="sidebar-copy">
            Dashboard operasional untuk orchestrasi scraping, monitoring worker, dan lab eksplorasi extractor.
          </p>
        </div>

        <nav className="sidebar-nav" aria-label="Primary">
          <button
            type="button"
            className={`nav-item ${activePage === "running-jobs" ? "active" : ""}`}
            onClick={() => setActivePage("running-jobs")}
          >
            <span className="nav-kicker">01</span>
            <span>Running Jobs</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-auth" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-auth")}
          >
            <span className="nav-kicker">02</span>
            <span>Instagram Auth</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-lab" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-lab")}
          >
            <span className="nav-kicker">03</span>
            <span>Instagram Lab</span>
          </button>
          <button
            type="button"
            className={`nav-item ${activePage === "instagram-targets" ? "active" : ""}`}
            onClick={() => setActivePage("instagram-targets")}
          >
            <span className="nav-kicker">04</span>
            <span>Instagram Targets</span>
          </button>
        </nav>

        <div className="sidebar-foot">
          <p className="mini-label">API</p>
          <p className="sidebar-metric">
            {health?.status === "ok" ? "Healthy" : "Unknown"}
          </p>
          <p className="sidebar-subtle">
            Environment: {health?.environment || "loading"}
          </p>
        </div>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <p className="mini-label">Analytics Dashboard</p>
            <h2 className="topbar-title">
              {activePage === "running-jobs"
                ? "Operational Scraping Workspace"
                : activePage === "instagram-auth"
                  ? "Instagram Account Authentication"
                : activePage === "instagram-targets"
                  ? "Instagram Target Account Registry"
                : "Instagram Direct Scraping Lab"}
            </h2>
          </div>
          <div className="topbar-actions">
            {activePage !== "instagram-lab" ? (
              <button className="ghost-button" type="button" onClick={() => void loadDashboard()}>
                Refresh Data
              </button>
            ) : null}
          </div>
        </header>

        {activePage === "running-jobs" ? (
          <>
            <section className="workspace-section">
              <div className="section-heading">
                <div>
                  <p className="mini-label">Overview</p>
                  <h3>Pipeline status and run control</h3>
                </div>
                <p className="section-copy">
                  Halaman ini fokus ke job execution, health API, dan riwayat hasil run worker.
                </p>
              </div>

              <div className="metric-grid">
                <article className="metric-card">
                  <p className="metric-label">Queued</p>
                  <p className="metric-value">{stats.queued}</p>
                  <p className="metric-foot">Menunggu dieksekusi</p>
                </article>
                <article className="metric-card">
                  <p className="metric-label">Running</p>
                  <p className="metric-value">{stats.running}</p>
                  <p className="metric-foot">Sedang diproses worker</p>
                </article>
                <article className="metric-card">
                  <p className="metric-label">Succeeded</p>
                  <p className="metric-value">{stats.succeeded}</p>
                  <p className="metric-foot">Run berhasil</p>
                </article>
                <article className="metric-card alert">
                  <p className="metric-label">Failed</p>
                  <p className="metric-value">{stats.failed}</p>
                  <p className="metric-foot">Perlu investigasi</p>
                </article>
              </div>

              <div className="overview-grid">
                <article className="panel command-panel">
                  <div className="panel-header">
                    <div>
                      <p className="mini-label">Command Center</p>
                      <h3>Run Instagram Worker</h3>
                    </div>
                    <span className="status-chip online">
                      {health?.status || "loading"}
                    </span>
                  </div>

                  <form className="job-form" onSubmit={handleSubmit}>
                    <label htmlFor="target-url">Target URL</label>
                    <input
                      id="target-url"
                      name="target-url"
                      type="url"
                      value={targetUrl}
                      onChange={(event) => setTargetUrl(event.target.value)}
                      placeholder="https://www.instagram.com/..."
                      required
                    />
                    <label htmlFor="job-account-id">Instagram Account</label>
                    <select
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
                    </select>
                    {!validAccounts.length ? (
                      <p className="status-text small">
                        Belum ada account dengan session VALID. Selesaikan login dulu di menu
                        Instagram Auth.
                      </p>
                    ) : null}
                    <label htmlFor="job-extraction-config">Extraction Config</label>
                    <select
                      id="job-extraction-config"
                      value={selectedExtractionConfigId}
                      onChange={(event) => setSelectedExtractionConfigId(event.target.value)}
                    >
                      <option value="">Tanpa config tersimpan</option>
                      {extractionConfigs
                        .filter((config) => config.extraction_mode === extractionMode)
                        .map((config) => (
                          <option key={config.id} value={config.id}>
                            {config.name}
                          </option>
                        ))}
                    </select>
                    <label htmlFor="job-extraction-mode">Extraction Mode</label>
                    <select
                      id="job-extraction-mode"
                      value={extractionMode}
                      onChange={(event) =>
                        setExtractionMode(event.target.value as ExtractionMode)
                      }
                    >
                      <option value="generic">Generic</option>
                      <option value="instagram_profile_posts">
                        Instagram Profile Posts
                      </option>
                    </select>
                    <div className="actions">
                      <button type="submit" disabled={isSubmitting}>
                        {isSubmitting ? "Running..." : "Run Worker"}
                      </button>
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => void loadDashboard()}
                      >
                        Sync
                      </button>
                    </div>
                  </form>
                </article>

                <article className="panel briefing-panel">
                  <div className="panel-header">
                    <div>
                      <p className="mini-label">Briefing</p>
                      <h3>Latest execution</h3>
                    </div>
                  </div>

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
                        <strong>{latestJob.extraction_mode}</strong>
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
                </article>
              </div>
            </section>

            <section className="workspace-section">
              <div className="section-heading">
                <div>
                  <p className="mini-label">Jobs</p>
                  <h3>Execution history</h3>
                </div>
                <p className="section-copy">
                  Ringkasan run dari API sebelum dipersist ke PostgreSQL.
                </p>
              </div>

              <article className="panel">
                <div className="panel-header">
                  <div>
                    <p className="mini-label">Recent Jobs</p>
                    <h3>Worker activity log</h3>
                  </div>
                </div>

                {jobs.length ? (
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
                        {jobs.map((job) => (
                          <tr key={job.job_id}>
                            <td>{job.service}</td>
                            <td>
                              <span className={`status-pill status-${job.status}`}>
                                {job.status}
                              </span>
                            </td>
                            <td className="target-cell">{job.target_url}</td>
                            <td>{job.extraction_mode}</td>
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
              </article>
            </section>
          </>
        ) : activePage === "instagram-auth" ? (
          <section className="workspace-section">
            <div className="section-heading">
              <div>
                <p className="mini-label">Accounts</p>
                <h3>Multi-account Instagram auth</h3>
              </div>
              <p className="section-copy">
                Setiap account memiliki storage state sendiri di database dan bisa dipakai ulang di lab scraping.
              </p>
            </div>

            <InstagramAuthPage
              accounts={accounts}
              selectedAccountId={selectedAccountId}
              onSelectAccount={handleSelectAccount}
              onRefreshAccounts={loadDashboard}
            />
          </section>
        ) : activePage === "instagram-targets" ? (
          <section className="workspace-section">
            <div className="section-heading">
              <div>
                <p className="mini-label">Targets</p>
                <h3>Profile target registry</h3>
              </div>
              <p className="section-copy">
                Kelola daftar account target Instagram yang akan dipakai sebagai sumber dropdown di mode profile posts.
              </p>
            </div>

            <InstagramTargetAccountsPage
              targets={targetAccounts}
              onRefreshTargets={loadDashboard}
            />
          </section>
        ) : (
          <section className="workspace-section">
            <div className="section-heading">
              <div>
                <p className="mini-label">Lab</p>
                <h3>Interactive scraping workspace</h3>
              </div>
              <p className="section-copy">
                Halaman ini khusus untuk eksperimen selector, pagination, dan preview hasil ekstraksi Instagram.
              </p>
            </div>

            <InstagramLab
              accounts={accounts}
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
