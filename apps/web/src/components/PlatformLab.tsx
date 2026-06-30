import { useEffect, useRef, useState } from "react";
import {
  createExtractionConfig,
  deleteExtractionConfig,
  type ExtractionMode,
  type SocialAccount,
  type ExtractionConfig,
  type SocialTargetAccount,
  type PlatformName,
  findPlatformNextButtons,
  getPlatformLabStatus,
  clickPlatformNext,
  closePlatformLab,
  openPlatformLab,
  refreshPlatformLab,
  scrollPlatformLabOnce,
  setPlatformExtractionMode,
  setPlatformNextButton,
  switchPlatformCandidate,
} from "../lib/api";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Input } from "./ui/input";
import { Select } from "./ui/select";

type Candidate = {
  selector?: string;
  row_count?: number;
  area?: number;
  score?: number;
  sample_texts?: string[];
};

type PreviewPayload = {
  url?: string;
  title?: string;
  candidate_count?: number;
  active_index?: number;
  active_candidate?: Candidate | null;
  columns?: string[];
  column_paths?: string[];
  rows?: string[][];
  raw_rows?: Array<Record<string, string>>;
  extracted_row_count?: number;
  message?: string;
  scroll?: Record<string, unknown> | null;
  extraction_mode?: ExtractionMode;
  source_row_count?: number;
  next_button_selector?: string;
};

type NextButtonResult = {
  items?: Array<{ selector?: string; text?: string }>;
  selected?: string;
};

type SessionStatus = {
  has_page: boolean;
  url: string;
  title: string;
  candidate_count: number;
  active_index: number;
  next_button_selector: string;
  session_state_available: boolean;
  extraction_mode: ExtractionMode;
};

type PlatformLabProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  extractionConfigs: ExtractionConfig[];
  targets: SocialTargetAccount[];
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshConfigs: () => Promise<void>;
};

type ColumnDraft = {
  sourcePath: string;
  label: string;
  enabled: boolean;
};

type ExtractionFieldOption = {
  table: "social_contents" | "social_comments";
  value: string;
  label: string;
};

const EXTRACTION_FIELD_OPTIONS: ExtractionFieldOption[] = [
  { table: "social_contents", value: "external_id", label: "External ID" },
  { table: "social_contents", value: "shortcode", label: "Shortcode" },
  { table: "social_contents", value: "content_url", label: "Content URL" },
  { table: "social_contents", value: "content_type", label: "Content Type" },
  { table: "social_contents", value: "media_type", label: "Media Type" },
  { table: "social_contents", value: "author_username", label: "Author Username" },
  { table: "social_contents", value: "caption", label: "Caption" },
  { table: "social_contents", value: "like_count", label: "Like Count" },
  { table: "social_contents", value: "comment_count", label: "Comment Count" },
  { table: "social_contents", value: "share_count", label: "Share Count" },
  { table: "social_contents", value: "view_count", label: "View Count" },
  { table: "social_contents", value: "published_at", label: "Published At" },
  { table: "social_comments", value: "comment_external_id", label: "Comment External ID" },
  { table: "social_comments", value: "parent_comment_id", label: "Parent Comment ID" },
  { table: "social_comments", value: "username", label: "Username" },
  { table: "social_comments", value: "comment_text", label: "Comment Text" },
  { table: "social_comments", value: "like_count", label: "Like Count" },
  { table: "social_comments", value: "reply_count", label: "Reply Count" },
  { table: "social_comments", value: "commented_at", label: "Commented At" },
];

const EXTRACTION_FIELD_GROUPS: Array<{
  table: ExtractionFieldOption["table"];
  title: string;
}> = [
  { table: "social_contents", title: "social_contents" },
  { table: "social_comments", title: "social_comments" },
];

function normalizeFieldKey(value: string) {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

function resolveFieldOptionValue(sourcePath: string, fallbackLabel: string) {
  const normalizedCandidates = [fallbackLabel, sourcePath]
    .map(normalizeFieldKey)
    .filter(Boolean);
  for (const candidate of normalizedCandidates) {
    const option = EXTRACTION_FIELD_OPTIONS.find((item) => item.value === candidate);
    if (option) {
      return option.value;
    }
  }
  return "";
}

function usesTargetAccount(mode: ExtractionMode) {
  return mode === "instagram_profile_posts";
}

function renderSummary(data: PreviewPayload | null) {
  if (!data || !data.active_candidate) {
    return data?.message || "Belum ada kandidat aktif.";
  }

  const candidate = data.active_candidate;
  const lines = [
    `Kandidat ${(data.active_index ?? 0) + 1}/${data.candidate_count ?? 0}`,
    `Rows terdeteksi: ${candidate.row_count ?? 0}`,
    `Rows ekstraksi: ${data.extracted_row_count ?? 0}`,
    `Area: ${candidate.area ?? 0}`,
    `Score: ${candidate.score ?? 0}`,
    `Selector: ${candidate.selector || "-"}`,
  ];

  const samples = candidate.sample_texts ?? [];
  if (samples.length) {
    lines.push("", "Sample:");
    samples.forEach((sample, index) => {
      lines.push(`${index + 1}. ${sample}`);
    });
  }

  const scroll = data.scroll ?? null;
  if (scroll) {
    lines.push("");
    lines.push(`Scroll target: ${String(scroll.target || "-")}`);
    lines.push(`Pakai last row: ${scroll.used_last_row ? "ya" : "tidak"}`);
    lines.push(`Attempt: ${String(scroll.attempts || 0)}`);
    lines.push(
      `Rows before/after: ${String(scroll.row_count_before || 0)}/${String(scroll.row_count_after || 0)}`,
    );
    lines.push(`Wait growth: ${scroll.waited_for_growth ? "ya" : "tidak"}`);
    lines.push(`Moved: ${scroll.moved ? "ya" : "tidak"}`);
    lines.push(`Reached end: ${scroll.reached_end ? "ya" : "tidak"}`);
  }

  return lines.join("\n");
}

export default function PlatformLab({
  accounts,
  platform,
  extractionConfigs,
  targets,
  selectedAccountId,
  onSelectAccount,
  onRefreshConfigs,
}: PlatformLabProps) {
  const validAccounts = accounts.filter((account) => account.session_status === "VALID");
  const [targetUrl, setTargetUrl] = useState("https://www.instagram.com/");
  const [selectedTargetId, setSelectedTargetId] = useState("");
  const [selectedExtractionConfigId, setSelectedExtractionConfigId] = useState("");
  const [configName, setConfigName] = useState("");
  const [columnDrafts, setColumnDrafts] = useState<ColumnDraft[]>([]);
  const [headless, setHeadless] = useState(true);
  const [status, setStatus] = useState("Belum ada halaman yang dibuka.");
  const [extractionMode, setExtractionMode] = useState<ExtractionMode>("generic");
  const [preview, setPreview] = useState<PreviewPayload | null>(null);
  const [nextButtons, setNextButtons] = useState<Array<{ selector?: string; text?: string }>>([]);
  const [selectedNext, setSelectedNext] = useState("");
  const [sessionStatus, setSessionStatus] = useState<SessionStatus | null>(null);
  const [minDelay, setMinDelay] = useState("10");
  const [maxDelay, setMaxDelay] = useState("20");
  const [stableRoundsLimit, setStableRoundsLimit] = useState("5");
  const [stopWhenStable, setStopWhenStable] = useState(true);
  const [autoScrollRunning, setAutoScrollRunning] = useState(false);
  const [busy, setBusy] = useState(false);
  const autoScrollRef = useRef(false);

  const selectedAccount = accounts.find((item) => item.id === selectedAccountId) || null;
  const selectedTarget = targets.find((item) => item.id === selectedTargetId) || null;
  const filteredExtractionConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === extractionMode,
  );

  useEffect(() => {
    async function loadStatus() {
      try {
        const data = await getPlatformLabStatus(platform);
        setSessionStatus(data);
        setExtractionMode(data.extraction_mode);
      } catch {
        // Lab can still render if worker is down.
      }
    }

    void loadStatus();
  }, [platform]);

  useEffect(() => {
    if (selectedTargetId && targets.some((target) => target.id === selectedTargetId)) {
      return;
    }
    setSelectedTargetId(targets[0]?.id || "");
  }, [selectedTargetId, targets]);

  useEffect(() => {
    if (
      selectedExtractionConfigId &&
      filteredExtractionConfigs.some((config) => config.id === selectedExtractionConfigId)
    ) {
      return;
    }
    setSelectedExtractionConfigId("");
  }, [filteredExtractionConfigs, selectedExtractionConfigId]);

  function handlePreview(data: PreviewPayload) {
    setPreview(data);
    setSessionStatus((current) =>
      current
        ? {
            ...current,
            has_page: Boolean(data.url),
            url: data.url || current.url,
            title: data.title || current.title,
            candidate_count: data.candidate_count ?? current.candidate_count,
            active_index: data.active_index ?? current.active_index,
            extraction_mode: data.extraction_mode ?? current.extraction_mode,
          }
        : current,
    );
    if (data.extraction_mode) {
      setExtractionMode(data.extraction_mode);
    }
    const nextColumns = (data.columns || []).map((label, index) => ({
      sourcePath: data.column_paths?.[index] || "",
      label: resolveFieldOptionValue(data.column_paths?.[index] || "", label),
      enabled: true,
    }));
    setColumnDrafts(nextColumns.filter((item) => item.sourcePath));
    if (data.active_candidate?.selector) {
      setConfigName((current) => current || `Config ${data.active_index ?? 0}`);
    }
  }

  async function runAction<T>(message: string, action: () => Promise<T>) {
    setBusy(true);
    setStatus(message);
    try {
      if (!selectedAccountId) {
        throw new Error("Pilih account Instagram terlebih dulu.");
      }
      await onSelectAccount(selectedAccountId);
      const result = await action();
      return result;
    } catch (error) {
      const text = error instanceof Error ? error.message : String(error);
      setStatus(text);
      throw error;
    } finally {
      setBusy(false);
    }
  }

  async function openPage() {
    const resolvedTargetUrl =
      usesTargetAccount(extractionMode)
        ? selectedTarget?.target_url || ""
        : targetUrl.trim();
    if (!resolvedTargetUrl) {
      setStatus("Target URL wajib diisi.");
      return;
    }
    const data = await runAction(
      "Membuka halaman via Playwright dan memindai kandidat area...",
      () =>
        openPlatformLab(
          platform,
          selectedAccountId,
          resolvedTargetUrl,
          headless,
          extractionMode,
          selectedExtractionConfigId || undefined,
        ),
    );
    handlePreview(data);
    setStatus("Preview siap. Gunakan `Coba Tabel Lain` untuk pindah kandidat.");
  }

  async function refreshPreview() {
    const data = await runAction("Mengambil ulang preview dari halaman aktif...", () =>
      refreshPlatformLab(platform),
    );
    handlePreview(data);
    setStatus("Preview berhasil diperbarui.");
  }

  async function changeCandidate(direction: "next" | "prev") {
    const path = direction === "next" ? "next-table" : "prev-table";
    const data = await runAction("Memindahkan kandidat area...", () =>
      switchPlatformCandidate(platform, path),
    );
    handlePreview(data);
    setStatus("Kandidat area diperbarui.");
  }

  async function loadNextButtons() {
    const data = (await runAction("Mencari kandidat tombol next di halaman...", () =>
      findPlatformNextButtons(platform),
    )) as NextButtonResult;
    setNextButtons(data.items ?? []);
    setSelectedNext(data.selected ?? "");
    setStatus("Daftar kandidat tombol next diperbarui.");
  }

  async function applyNextButton() {
    if (!selectedNext) {
      setStatus("Pilih selector next lebih dulu.");
      return;
    }
    await runAction("Menyimpan selector next aktif...", () =>
      setPlatformNextButton(platform, selectedNext),
    );
    setStatus("Selector next aktif sudah disimpan.");
  }

  async function clickNext() {
    const data = await runAction("Mengklik tombol next lalu memindai ulang kandidat...", () =>
      clickPlatformNext(platform),
    );
    handlePreview(data);
    setStatus("Halaman berikutnya berhasil dibuka.");
  }

  function parseDelay(value: string, fallback: number) {
    const parsed = Number.parseFloat(value);
    if (Number.isNaN(parsed) || parsed < 0) {
      return fallback;
    }
    return parsed;
  }

  function parsePositiveInteger(value: string, fallback: number) {
    const parsed = Number.parseInt(value, 10);
    if (Number.isNaN(parsed) || parsed < 1) {
      return fallback;
    }
    return parsed;
  }

  async function scrollOnce() {
    const data = await scrollPlatformLabOnce(
      platform,
      parseDelay(minDelay, 1),
      Math.max(parseDelay(minDelay, 1), parseDelay(maxDelay, 2)),
    );
    handlePreview(data);
    return data;
  }

  async function startAutoScroll() {
    if (autoScrollRunning) {
      return;
    }

    setAutoScrollRunning(true);
    autoScrollRef.current = true;
    setBusy(true);
    setStatus("Scroll otomatis berjalan...");

    const stopAtStable = stopWhenStable;
    const stableLimit = parsePositiveInteger(stableRoundsLimit, 5);
    let lastExtractedRowCount = -1;
    let stableRounds = 0;

    try {
      await onSelectAccount(selectedAccountId);
      while (autoScrollRef.current) {
        const data = await scrollOnce();
        const scrollInfo = data.scroll ?? {};
        const extractedRowCount = data.extracted_row_count ?? 0;

        if (stopAtStable) {
          if (extractedRowCount <= lastExtractedRowCount) {
            stableRounds += 1;
          } else {
            stableRounds = 0;
          }
          lastExtractedRowCount = extractedRowCount;

          if (stableRounds >= stableLimit) {
            setStatus(
              `Scroll otomatis selesai: data tidak bertambah selama ${stableLimit} putaran.`,
            );
            break;
          }
        }

        if (!scrollInfo.moved || scrollInfo.reached_end) {
          setStatus("Scroll otomatis selesai: area scroll sudah mencapai akhir.");
          break;
        }

        setStatus(
          `Scroll otomatis berjalan... top ${String(scrollInfo.after_top || 0)}/${String(
            scrollInfo.max_top || 0,
          )} | rows ${extractedRowCount} | delta ${String(
            scrollInfo.row_count_before || 0,
          )}->${String(scrollInfo.row_count_after || 0)} | stagnan ${stableRounds}/${stableLimit}`,
        );
      }
    } catch (error) {
      const text = error instanceof Error ? error.message : String(error);
      setStatus(`Gagal scroll otomatis: ${text}`);
    } finally {
      autoScrollRef.current = false;
      setAutoScrollRunning(false);
      setBusy(false);
    }
  }

  function stopAutoScroll() {
    autoScrollRef.current = false;
    setAutoScrollRunning(false);
    setStatus("Scroll otomatis dihentikan.");
  }

  async function closeSession() {
    await runAction("Menutup session worker...", () => closePlatformLab(platform));
    setPreview(null);
    setNextButtons([]);
    setSelectedNext("");
    setSessionStatus((current) =>
      current
        ? {
            ...current,
            has_page: false,
            url: "",
            title: "",
            candidate_count: 0,
            active_index: 0,
          }
        : current,
    );
    setStatus("Session worker ditutup.");
  }

  async function changeExtractionMode(nextMode: ExtractionMode) {
    setExtractionMode(nextMode);
    if (!sessionStatus?.has_page) {
      return;
    }
    const data = await runAction("Mengubah extraction mode...", () =>
      setPlatformExtractionMode(platform, nextMode),
    );
    handlePreview(data);
    setStatus("Extraction mode diperbarui.");
  }

  async function handleAccountChange(accountId: string) {
    if (!accountId) {
      return;
    }
    setBusy(true);
    setStatus("Memilih account Instagram aktif...");
    try {
      await onSelectAccount(accountId);
      const session = await getPlatformLabStatus(platform).catch(() => null);
      if (session) {
        setSessionStatus(session);
      }
      setStatus("Account aktif diperbarui.");
    } catch (error) {
      const text = error instanceof Error ? error.message : String(error);
      setStatus(text);
    } finally {
      setBusy(false);
    }
  }

  function updateColumnDraft(index: number, changes: Partial<ColumnDraft>) {
    setColumnDrafts((current) =>
      current.map((item, itemIndex) =>
        itemIndex === index
          ? {
              ...item,
              ...changes,
            }
          : item,
      ),
    );
  }

  async function saveExtractionConfig() {
    const candidateSelector = preview?.active_candidate?.selector || "";
    const columns = columnDrafts
      .filter((item) => item.enabled && item.sourcePath && item.label.trim())
      .map((item) => ({
        source_path: item.sourcePath,
        label: item.label.trim(),
      }));

    if (!candidateSelector) {
      setStatus("Buka preview dan pilih kandidat tabel dulu sebelum menyimpan config.");
      return;
    }
    if (!configName.trim()) {
      setStatus("Nama config wajib diisi.");
      return;
    }
    if (!columns.length) {
      setStatus("Pilih minimal satu kolom untuk config.");
      return;
    }

    setBusy(true);
    setStatus("Menyimpan extraction config...");
    try {
      await createExtractionConfig({
        platform,
        name: configName,
        extraction_mode: extractionMode,
        candidate_selector: candidateSelector,
        next_button_selector: preview?.next_button_selector || selectedNext || null,
        columns,
      });
      await onRefreshConfigs();
      setStatus("Extraction config berhasil disimpan.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function deleteSelectedConfig() {
    if (!selectedExtractionConfigId) {
      setStatus("Pilih config yang ingin dihapus.");
      return;
    }
    setBusy(true);
    setStatus("Menghapus extraction config...");
    try {
      await deleteExtractionConfig(platform, selectedExtractionConfigId);
      await onRefreshConfigs();
      setSelectedExtractionConfigId("");
      setStatus("Extraction config dihapus.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="lab-shell">
      <div className="lab-sidebar panel">
        <div className="lab-header">
          <p className="eyebrow">Lab</p>
          <h2>Instagram Direct Scraping</h2>
          <p className="lede compact">
            Eksperimen selector, pagination, dan preview hasil ekstraksi dengan account Instagram yang dipilih dari registry.
          </p>
        </div>

        <label className="field-block">
          <span>Instagram Account</span>
          <select
            value={selectedAccountId}
            onChange={(event) => void handleAccountChange(event.target.value)}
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
            <span>Belum ada account dengan session VALID.</span>
          ) : null}
        </label>

        {usesTargetAccount(extractionMode) ? (
          <label className="field-block">
            <span>Target Account</span>
            <select
              value={selectedTargetId}
              onChange={(event) => setSelectedTargetId(event.target.value)}
            >
              <option value="">Pilih target account</option>
              {targets.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.label} (@{target.username})
                </option>
              ))}
            </select>
          </label>
        ) : (
          <label className="field-block">
            <span>Target URL</span>
            <input
              type="url"
              value={targetUrl}
              onChange={(event) => setTargetUrl(event.target.value)}
              placeholder="https://example.com"
            />
          </label>
        )}

        {usesTargetAccount(extractionMode) && selectedTarget ? (
          <div className="status-card">
            <p className="status-label">Target Profile</p>
            <p className="status-text small">@{selectedTarget.username}</p>
            <p className="status-text small">{selectedTarget.target_url}</p>
          </div>
        ) : null}

        <label className="check-row">
          <input
            type="checkbox"
            checked={headless}
            onChange={(event) => setHeadless(event.target.checked)}
          />
          <span>Jalankan headless</span>
        </label>

        <label className="field-block">
          <span>Extraction Mode</span>
          <select
            value={extractionMode}
            onChange={(event) =>
              void changeExtractionMode(event.target.value as ExtractionMode)
            }
          >
            <option value="generic">Generic</option>
            <option value="instagram_profile_posts">Instagram Profile Posts</option>
            <option value="instagram_post_captions">
              Instagram Post Captions
            </option>
          </select>
        </label>

        <label className="field-block">
          <span>Extraction Config</span>
          <select
            value={selectedExtractionConfigId}
            onChange={(event) => setSelectedExtractionConfigId(event.target.value)}
          >
            <option value="">Tanpa config tersimpan</option>
            {filteredExtractionConfigs.map((config) => (
              <option key={config.id} value={config.id}>
                {config.name}
              </option>
            ))}
          </select>
        </label>

        <div className="status-card">
          <p className="status-label">Account</p>
          <p className="status-text small">
            {selectedAccount
              ? `${selectedAccount.label}${selectedAccount.username ? ` (@${selectedAccount.username})` : ""}`
              : "Belum ada account dipilih"}
          </p>
          <p className="status-text small">
            Session status: {selectedAccount?.session_status || "UNKNOWN"}
          </p>
        </div>

        <div className="button-grid-two">
          <button onClick={() => void openPage()} disabled={busy || autoScrollRunning}>
            Buka Halaman
          </button>
          <button className="secondary" onClick={() => void refreshPreview()} disabled={busy || autoScrollRunning}>
            Refresh Preview
          </button>
          <button className="secondary" onClick={() => void changeCandidate("prev")} disabled={busy || autoScrollRunning}>
            Tabel Sebelumnya
          </button>
          <button className="secondary" onClick={() => void changeCandidate("next")} disabled={busy || autoScrollRunning}>
            Coba Tabel Lain
          </button>
        </div>

        <div className="separator-line" />

        <div className="section-copy">
          <h3>Extraction Config</h3>
          <p>Pilih field tujuan dari tabel `social_contents` atau `social_comments` agar mapping ke database lebih rapi.</p>
        </div>

        <label className="field-block">
          <span>Nama Config</span>
          <Input
            value={configName}
            onChange={(event) => setConfigName(event.target.value)}
            placeholder="Mis. Profile Posts Default"
          />
        </label>

        <div className="column-config-list">
          {columnDrafts.length ? (
            columnDrafts.map((column, index) => (
              <div className="column-config-row" key={column.sourcePath}>
                <Checkbox
                  className="column-config-check"
                  checked={column.enabled}
                  onChange={(event) => updateColumnDraft(index, { enabled: event.target.checked })}
                />
                <Input className="column-config-source" value={column.sourcePath} readOnly />
                <Select
                  className="column-config-select"
                  value={column.label}
                  onChange={(event) => updateColumnDraft(index, { label: event.target.value })}
                >
                  <option value="">Pilih field tujuan</option>
                  {EXTRACTION_FIELD_GROUPS.map((group) => (
                    <optgroup key={group.table} label={group.title}>
                      {EXTRACTION_FIELD_OPTIONS.filter((item) => item.table === group.table).map(
                        (item) => (
                          <option key={`${item.table}.${item.value}`} value={item.value}>
                            {item.label} ({item.value})
                          </option>
                        ),
                      )}
                    </optgroup>
                  ))}
                </Select>
              </div>
            ))
          ) : (
            <p className="status-text small">Kolom akan muncul setelah preview tabel tersedia.</p>
          )}
        </div>

        <div className="button-grid-two">
          <Button
            variant="secondary"
            onClick={() => void saveExtractionConfig()}
            disabled={busy || autoScrollRunning}
          >
            Simpan Config
          </Button>
          <Button
            variant="secondary"
            onClick={() => void deleteSelectedConfig()}
            disabled={busy || autoScrollRunning || !selectedExtractionConfigId}
          >
            Hapus Config
          </Button>
        </div>

        <div className="separator-line" />

        <div className="section-copy">
          <h3>Navigasi Halaman</h3>
          <p>Cari kandidat tombol `next`, pilih salah satu, lalu klik untuk pindah halaman.</p>
        </div>

        <div className="button-grid-two">
          <button className="secondary" onClick={() => void loadNextButtons()} disabled={busy || autoScrollRunning}>
            Temukan Tombol Next
          </button>
          <select value={selectedNext} onChange={(event) => setSelectedNext(event.target.value)}>
            <option value="">
              {nextButtons.length ? "Pilih selector next" : "Belum ada selector next"}
            </option>
            {nextButtons.map((item) => {
              const selector = item.selector || "";
              return (
                <option key={selector} value={selector}>
                  {(item.text || "(tanpa teks)") + " | " + selector}
                </option>
              );
            })}
          </select>
          <button className="secondary" onClick={() => void applyNextButton()} disabled={busy || autoScrollRunning}>
            Pakai Selector Next
          </button>
          <button className="secondary" onClick={() => void clickNext()} disabled={busy || autoScrollRunning}>
            Klik Next
          </button>
        </div>

        <div className="separator-line" />

        <div className="section-copy">
          <h3>Scroll Otomatis</h3>
          <p>Mode lab untuk menambah preview hasil ekstraksi sambil scroll bertahap.</p>
        </div>

        <div className="delay-grid">
          <label className="field-block">
            <span>Jeda Min (detik)</span>
            <input value={minDelay} onChange={(event) => setMinDelay(event.target.value)} />
          </label>
          <label className="field-block">
            <span>Jeda Max (detik)</span>
            <input value={maxDelay} onChange={(event) => setMaxDelay(event.target.value)} />
          </label>
        </div>

        <div className="button-grid-two">
          <button onClick={() => void startAutoScroll()} disabled={busy || autoScrollRunning}>
            Mulai Scroll Otomatis
          </button>
          <button
            className="secondary"
            onClick={stopAutoScroll}
            disabled={!autoScrollRunning}
          >
            Stop Scroll Otomatis
          </button>
        </div>

        <label className="check-row">
          <input
            type="checkbox"
            checked={stopWhenStable}
            onChange={(event) => setStopWhenStable(event.target.checked)}
          />
          <span>Stop saat data tidak bertambah</span>
        </label>

        <label className="field-block">
          <span>Batas stagnan (putaran)</span>
          <input
            value={stableRoundsLimit}
            onChange={(event) => setStableRoundsLimit(event.target.value)}
          />
        </label>

        <div className="button-grid-two">
          <button className="secondary button-span-two" onClick={() => void closeSession()} disabled={busy || autoScrollRunning}>
            Tutup Session
          </button>
        </div>

        <div className="separator-line" />

        <div className="status-card">
          <p className="status-label">Status</p>
          <p className="status-text">{status}</p>
        </div>

        <div className="status-card">
          <p className="status-label">Ringkasan</p>
          <pre className="summary-box">{renderSummary(preview)}</pre>
        </div>

        <div className="status-card">
          <p className="status-label">Session</p>
          <p className="status-text small">
            {sessionStatus?.session_state_available
              ? "Storage state tersedia"
              : "Storage state belum tersedia"}
          </p>
          <p className="status-text small">Mode: {extractionMode}</p>
        </div>
      </div>

      <div className="lab-content">
        <article className="panel preview-panel">
          <p className="content-label">Preview Tabel</p>
          <h3 className="content-title">{preview?.title || "Belum ada data"}</h3>
          <p className="page-meta">
            {preview?.url || "-"} | kandidat {preview?.candidate_count ?? 0}
          </p>

          <div className="table-shell table-shell-tall preview-table-shell">
            {preview?.columns?.length && preview?.rows?.length ? (
              <table className="data-table preview-data-table">
                <thead>
                  <tr>
                    {preview.columns.map((column) => (
                      <th key={column}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.rows.map((row, rowIndex) => (
                    <tr key={`${rowIndex}-${row.join("|")}`}>
                      {row.map((value, cellIndex) => (
                        <td key={`${rowIndex}-${cellIndex}`}>{value || ""}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="empty-state">Belum ada hasil preview.</div>
            )}
          </div>
        </article>

        <article className="panel raw-panel">
          <div className="raw-header">
            <h3>Raw Row Preview</h3>
            <p>Payload mentah per baris untuk melihat field hasil ekstraksi.</p>
          </div>
          <pre className="raw-output raw-output-tall">
            {JSON.stringify(preview?.raw_rows || [], null, 2)}
          </pre>
        </article>
      </div>
    </section>
  );
}
