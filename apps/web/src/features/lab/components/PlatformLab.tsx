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
  openPlatformLab,
  refreshPlatformLab,
  restartPlatformLabBrowser,
  scrollPlatformLabAuto,
  scrollPlatformLabOnce,
  setPlatformExtractionMode,
  setPlatformExtractionProfile,
  setPlatformNextButton,
  stopPlatformLabAutoScroll,
  startPlatformLabBrowser,
  stopPlatformLabBrowser,
  switchPlatformCandidate,
  listExtractionFieldOptions,
  type ExtractionFieldOption,
  updateExtractionConfig,
} from "../../../lib/api";
import { Button } from "../../../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../../../components/ui/card";
import { Checkbox } from "../../../components/ui/checkbox";
import { Input } from "../../../components/ui/input";
import { Select } from "../../../components/ui/select";
import {
  EXTRACTION_FIELD_GROUPS,
  extractionConfigOptionLabel,
  platformDisplayLabel,
  renderSummary,
  resolveFieldOptionValue,
  usesTargetAccount,
} from "./helpers";
import type { NextButtonResult, PreviewPayload } from "./types";
import { usePlatformLab } from "../hooks/usePlatformLab";

type SessionStatus = {
  has_browser: boolean;
  has_context: boolean;
  has_page: boolean;
  url: string;
  title: string;
  candidate_count: number;
  active_index: number;
  next_button_selector: string;
  session_state_available: boolean;
  extraction_mode: ExtractionMode;
  headless: boolean;
};

type PlatformLabProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  extractionConfigs: ExtractionConfig[];
  targets: SocialTargetAccount[];
  activeJobCount: number;
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshConfigs: () => Promise<void>;
};

type ColumnDraft = {
  sourcePath: string;
  label: string;
  enabled: boolean;
};

const AUTO_SCROLL_PREVIEW_REFRESH_MS = 2500;

export default function PlatformLab({
  accounts,
  platform,
  extractionConfigs,
  targets,
  activeJobCount,
  selectedAccountId,
  onSelectAccount,
  onRefreshConfigs,
}: PlatformLabProps) {
  const [targetUrl, setTargetUrl] = useState("https://www.instagram.com/");
  const [selectedTargetId, setSelectedTargetId] = useState("");
  const [selectedExtractionConfigId, setSelectedExtractionConfigId] = useState("");
  const [configName, setConfigName] = useState("");
  const [columnDrafts, setColumnDrafts] = useState<ColumnDraft[]>([]);
  const [headless, setHeadless] = useState(true);
  const [extractionFieldOptions, setExtractionFieldOptions] = useState<ExtractionFieldOption[]>([]);
  const [status, setStatus] = useState("Belum ada halaman yang dibuka.");
  const [extractionMode, setExtractionMode] = useState<ExtractionMode>("comment");
  const [preview, setPreview] = useState<PreviewPayload | null>(null);
  const [nextButtons, setNextButtons] = useState<Array<{ selector?: string; text?: string }>>([]);
  const [selectedNext, setSelectedNext] = useState("");
  const [sessionStatus, setSessionStatus] = useState<SessionStatus | null>(null);
  const [minDelay, setMinDelay] = useState("10");
  const [maxDelay, setMaxDelay] = useState("20");
  const [maxScroll, setMaxScroll] = useState("50");
  const [maxItem, setMaxItem] = useState("300");
  const [stableRoundsLimit, setStableRoundsLimit] = useState("5");
  const [stopWhenStable, setStopWhenStable] = useState(true);
  const [autoScrollRunning, setAutoScrollRunning] = useState(false);
  const [busy, setBusy] = useState(false);
  const autoScrollRef = useRef(false);
  const previewRefreshTimerRef = useRef<number | null>(null);
  const previewRefreshInFlightRef = useRef(false);
  const labLocked = activeJobCount > 0;
  const interactionDisabled = busy || autoScrollRunning || labLocked;
  const {
    filteredExtractionConfigs,
    isSavedConfigSelected,
    selectedAccount,
    selectedExtractionConfig,
    selectedTarget,
    validAccounts,
  } = usePlatformLab({
    accounts,
    extractionConfigs,
    targets,
    selectedAccountId,
    selectedTargetId,
    selectedExtractionConfigId,
    extractionMode,
  });

  useEffect(() => {
    async function loadStatus() {
      try {
        const data = await getPlatformLabStatus(platform);
        setSessionStatus(data);
        setExtractionMode(data.extraction_mode);
        setHeadless(data.headless);
      } catch {
        // Lab can still render if worker is down.
      }
    }

    void loadStatus();
  }, [platform]);

  useEffect(() => {
    async function loadFieldOptions() {
      try {
        const data = await listExtractionFieldOptions(platform);
        setExtractionFieldOptions(data.items);
      } catch {
        setExtractionFieldOptions([]);
      }
    }

    void loadFieldOptions();
  }, [platform]);

  useEffect(() => {
    if (selectedTargetId && targets.some((target) => String(target.id) === selectedTargetId)) {
      return;
    }
    setSelectedTargetId(targets[0] ? String(targets[0].id) : "");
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

  useEffect(() => {
    async function applySelectedConfig() {
      if (!sessionStatus?.has_page) {
        return;
      }
      try {
        setBusy(true);
        setStatus("Menerapkan extraction config ke session aktif...");
        const data = await setPlatformExtractionProfile(
          platform,
          selectedExtractionConfigId || undefined,
        );
        handlePreview(data);
        setStatus(
          selectedExtractionConfigId
            ? "Extraction config aktif berhasil diterapkan."
            : "Extraction config dilepas dari session aktif.",
        );
      } catch (error) {
        setStatus(error instanceof Error ? error.message : String(error));
      } finally {
        setBusy(false);
      }
    }

    void applySelectedConfig();
  }, [platform, selectedExtractionConfigId, sessionStatus?.has_page]);

  useEffect(() => {
    if (selectedExtractionConfig) {
      setConfigName(selectedExtractionConfig.name);
      setColumnDrafts(
        selectedExtractionConfig.columns.map((column) => ({
          sourcePath: column.source_path,
          label: column.label,
          enabled: true,
        })),
      );
      return;
    }
    setConfigName("");
  }, [selectedExtractionConfig]);

  useEffect(() => {
    if (!extractionFieldOptions.length || !columnDrafts.length) {
      return;
    }
    setColumnDrafts((current) =>
      current.map((item) =>
        item.label
          ? item
          : {
              ...item,
              label: resolveFieldOptionValue(extractionFieldOptions, item.sourcePath, item.label),
            },
      ),
    );
  }, [columnDrafts.length, extractionFieldOptions]);

  useEffect(() => {
    return () => {
      autoScrollRef.current = false;
      if (previewRefreshTimerRef.current !== null) {
        window.clearTimeout(previewRefreshTimerRef.current);
      }
    };
  }, []);

  function handlePreview(data: PreviewPayload) {
    setPreview(data);
    setSessionStatus((current) =>
      current
        ? {
            ...current,
            has_browser: true,
            has_context: true,
            has_page: Boolean(data.url),
            url: data.url || current.url,
            title: data.title || current.title,
            candidate_count: data.candidate_count ?? current.candidate_count,
            active_index: data.active_index ?? current.active_index,
            extraction_mode: data.extraction_mode ?? current.extraction_mode,
            headless: Boolean(data.headless ?? current.headless),
          }
        : current,
    );
    if (data.extraction_mode) {
      setExtractionMode(data.extraction_mode);
    }
    if (!selectedExtractionConfigId) {
      const nextColumns = (data.columns || []).map((label, index) => ({
        sourcePath: data.column_paths?.[index] || "",
        label: resolveFieldOptionValue(
          extractionFieldOptions,
          data.column_paths?.[index] || "",
          label,
        ),
        enabled: true,
      }));
      setColumnDrafts(nextColumns.filter((item) => item.sourcePath));
      if (data.active_candidate?.selector) {
        setConfigName((current) => current || `Config ${data.active_index ?? 0}`);
      }
    }
  }

  function clearPreviewRefreshTimer() {
    if (previewRefreshTimerRef.current !== null) {
      window.clearTimeout(previewRefreshTimerRef.current);
      previewRefreshTimerRef.current = null;
    }
  }

  function schedulePreviewRefresh(delayMs = AUTO_SCROLL_PREVIEW_REFRESH_MS) {
    clearPreviewRefreshTimer();
    if (!autoScrollRef.current) {
      return;
    }
    previewRefreshTimerRef.current = window.setTimeout(() => {
      void refreshPreviewWhileScrolling();
    }, delayMs);
  }

  async function refreshPreviewWhileScrolling() {
    if (!autoScrollRef.current || previewRefreshInFlightRef.current) {
      return;
    }
    previewRefreshInFlightRef.current = true;
    try {
      const data = await refreshPlatformLab(platform, false);
      if (autoScrollRef.current) {
        handlePreview(data);
      }
    } catch {
      // Best effort only while auto scroll is still running.
    } finally {
      previewRefreshInFlightRef.current = false;
      if (autoScrollRef.current) {
        schedulePreviewRefresh();
      }
    }
  }

  async function runAction<T>(message: string, action: () => Promise<T>) {
    setBusy(true);
    setStatus(message);
    try {
      if (!selectedAccountId) {
        throw new Error(`Pilih account ${platformDisplayLabel(platform)} terlebih dulu.`);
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
    if (!sessionStatus?.has_browser) {
      setStatus("Start Chromium dulu sebelum menjalankan flow.");
      return;
    }
    const resolvedTargetUrl =
      usesTargetAccount(extractionMode)
        ? selectedTarget?.target_url || ""
        : targetUrl.trim();
    if (!resolvedTargetUrl) {
      setStatus("Target URL wajib diisi.");
      return;
    }
    const data = await runAction(
      "Menjalankan flow scraping dan memindai kandidat area...",
      () =>
        openPlatformLab(
          platform,
          selectedAccountId,
          resolvedTargetUrl,
          sessionStatus.headless,
          extractionMode,
          selectedExtractionConfigId || undefined,
        ),
    );
    handlePreview(data);
    setStatus("Flow siap. Gunakan `Coba Tabel Lain` untuk pindah kandidat.");
  }

  async function startChromium() {
    if (!selectedAccountId) {
      setStatus(`Pilih account ${platformDisplayLabel(platform)} terlebih dulu.`);
      return;
    }
    const data = await runAction("Menjalankan Chromium untuk lab...", () =>
      startPlatformLabBrowser(platform, selectedAccountId, headless),
    );
    setSessionStatus(data);
    setHeadless(Boolean(data.headless));
    setStatus(`Chromium aktif (${headless ? "headless" : "headed"}).`);
  }

  async function restartChromium() {
    if (!selectedAccountId) {
      setStatus(`Pilih account ${platformDisplayLabel(platform)} terlebih dulu.`);
      return;
    }
    const data = await runAction("Merestart Chromium untuk lab...", () =>
      restartPlatformLabBrowser(platform, selectedAccountId, headless),
    );
    setPreview(null);
    setNextButtons([]);
    setSelectedNext("");
    setSessionStatus(data);
    setHeadless(Boolean(data.headless));
    setStatus(`Chromium direstart (${headless ? "headless" : "headed"}).`);
  }

  async function stopChromium() {
    setBusy(true);
    setStatus("Menghentikan Chromium untuk lab...");
    try {
      const data = await stopPlatformLabBrowser(platform);
      autoScrollRef.current = false;
      setAutoScrollRunning(false);
      setPreview(null);
      setNextButtons([]);
      setSelectedNext("");
      setSessionStatus(data);
      setHeadless(Boolean(data.headless));
      setStatus("Chromium dihentikan.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function refreshPreview() {
    const data = await runAction("Mengambil ulang preview dari halaman aktif...", () =>
      refreshPlatformLab(platform, true),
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
    if (!sessionStatus?.has_page) {
      setStatus("Jalankan flow `Start` dulu sebelum scroll otomatis.");
      return;
    }

    setAutoScrollRunning(true);
    autoScrollRef.current = true;
    setBusy(true);
    setStatus("Scroll otomatis berjalan. Preview akan diperbarui bertahap...");

    try {
      await onSelectAccount(selectedAccountId);
      schedulePreviewRefresh(0);
      const data = await scrollPlatformLabAuto(platform, {
        min_delay: parseDelay(minDelay, 1),
        max_delay: Math.max(parseDelay(minDelay, 1), parseDelay(maxDelay, 2)),
        max_scroll: parsePositiveInteger(maxScroll, 50),
        stop_after_no_new_items: stopWhenStable
          ? parsePositiveInteger(stableRoundsLimit, 5)
          : 9999,
        max_posts: parsePositiveInteger(maxItem, 300),
      });
      handlePreview(data);
      const scrollPlan = data.scroll_plan ?? {};
      const stopReason = String(scrollPlan.stop_reason || "completed");
      const totalRows = Number(data.extracted_row_count || 0);
      if (stopReason === "stop_after_no_new_items") {
        setStatus(
          `Scroll otomatis selesai: data tidak bertambah selama ${String(
            scrollPlan.stop_after_no_new_items || stableRoundsLimit,
          )} putaran.`,
        );
      } else if (stopReason === "cancelled") {
        setStatus("Scroll otomatis dihentikan.");
      } else {
        setStatus(`Scroll otomatis selesai: ${stopReason} | rows ${String(totalRows)}.`);
      }
    } catch (error) {
      const text = error instanceof Error ? error.message : String(error);
      setStatus(`Gagal scroll otomatis: ${text}`);
    } finally {
      autoScrollRef.current = false;
      clearPreviewRefreshTimer();
      setAutoScrollRunning(false);
      setBusy(false);
    }
  }

  async function stopAutoScroll() {
    autoScrollRef.current = false;
    clearPreviewRefreshTimer();
    setAutoScrollRunning(false);
    try {
      await stopPlatformLabAutoScroll(platform);
    } catch {
      // Best effort only.
    }
    setStatus("Scroll otomatis dihentikan.");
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
        setHeadless(session.headless);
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
      if (selectedExtractionConfigId) {
        await updateExtractionConfig(selectedExtractionConfigId, {
          platform,
          name: configName,
          extraction_mode: extractionMode,
          candidate_selector: candidateSelector,
          next_button_selector: preview?.next_button_selector || selectedNext || null,
          columns,
        });
      } else {
        await createExtractionConfig({
          platform,
          name: configName,
          extraction_mode: extractionMode,
          candidate_selector: candidateSelector,
          next_button_selector: preview?.next_button_selector || selectedNext || null,
          columns,
        });
      }
      await onRefreshConfigs();
      setStatus(
        selectedExtractionConfigId
          ? "Extraction config berhasil diperbarui."
          : "Extraction config berhasil disimpan.",
      );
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
          <h2>{platformDisplayLabel(platform)} Direct Scraping</h2>
          <p className="lede compact">
            Eksperimen selector, pagination, dan preview hasil ekstraksi dengan account aktif dari registry platform.
          </p>
        </div>

        <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
          <CardHeader className="gap-2 p-5">
            <CardTitle className="text-base">Browser Session</CardTitle>
            <CardDescription>
              Nyalakan Chromium sekali untuk sesi lab, lalu gunakan berulang selama eksplorasi selector dan preview.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 p-5 pt-0">
            <label className="grid gap-2">
              <span className="text-sm text-[var(--muted)]">{platformDisplayLabel(platform)} Account</span>
              <Select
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
              </Select>
              {!validAccounts.length ? (
                <span className="text-sm text-[var(--muted)]">Belum ada account dengan session VALID.</span>
              ) : null}
            </label>

            <label className="flex items-center gap-3 rounded-2xl border border-[rgba(29,107,79,0.08)] bg-white/65 px-4 py-3">
              <Checkbox
                checked={headless}
                onChange={(event) => setHeadless(event.target.checked)}
              />
              <span className="text-sm font-medium text-[var(--accent-ink)]">Jalankan headless</span>
            </label>

            <div className="grid gap-1 text-sm text-[var(--muted)]">
              <p>
                Account: {selectedAccount
                  ? `${selectedAccount.label}${selectedAccount.username ? ` (@${selectedAccount.username})` : ""}`
                  : "belum dipilih"}
              </p>
              <p>Session status: {selectedAccount?.session_status || "UNKNOWN"}</p>
              <p>Browser: {sessionStatus?.has_browser ? "aktif" : "mati"}</p>
              <p>Page: {sessionStatus?.has_page ? "aktif" : "belum dibuka"}</p>
              <p>Mode: {sessionStatus?.headless ? "headless" : "headed"}</p>
            </div>

            <div className="button-grid-two">
              <Button
                onClick={() => void startChromium()}
                disabled={interactionDisabled || Boolean(sessionStatus?.has_browser)}
              >
                Start Chromium
              </Button>
              <Button
                variant="secondary"
                onClick={() => void stopChromium()}
                disabled={interactionDisabled || !sessionStatus?.has_browser}
              >
                Stop Chromium
              </Button>
              <Button
                variant="secondary"
                className="col-span-2"
                onClick={() => void restartChromium()}
                disabled={interactionDisabled || !sessionStatus?.has_browser}
              >
                Restart Chromium
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
          <CardContent className="grid gap-2 p-4">
            <p className="status-label">Status</p>
            <p className="status-text">{status}</p>
            {labLocked ? (
              <p className="status-warning">
                Instagram Lab dikunci sementara karena masih ada {activeJobCount} job aktif di
                Running Jobs. Tunggu sampai semua proses selesai sebelum memakai session Lab.
              </p>
            ) : null}
          </CardContent>
        </Card>

        <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
          <CardHeader className="gap-2 p-5">
            <CardTitle className="text-base">Flow Setup</CardTitle>
            <CardDescription>
              Tentukan target dan mode ekstraksi, lalu jalankan flow pada browser session yang sudah aktif.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 p-5 pt-0">
            {usesTargetAccount(extractionMode) ? (
              <label className="grid gap-2">
                <span className="text-sm text-[var(--muted)]">Target Account</span>
                <Select
                  value={selectedTargetId}
                  onChange={(event) => setSelectedTargetId(event.target.value)}
                >
                  <option value="">Pilih target account</option>
                  {targets.map((target) => (
                    <option key={target.id} value={String(target.id)}>
                      {target.label} (@{target.username})
                    </option>
                  ))}
                </Select>
              </label>
            ) : (
              <label className="grid gap-2">
                <span className="text-sm text-[var(--muted)]">Target URL</span>
                <Input
                  type="url"
                  value={targetUrl}
                  onChange={(event) => setTargetUrl(event.target.value)}
                  placeholder="https://example.com"
                />
              </label>
            )}

            {usesTargetAccount(extractionMode) && selectedTarget ? (
              <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
                <CardContent className="grid gap-2 p-4">
                  <p className="status-label">Target Profile</p>
                  <p className="text-sm text-[var(--muted)]">@{selectedTarget.username}</p>
                  <p className="text-sm text-[var(--muted)]">{selectedTarget.target_url}</p>
                </CardContent>
              </Card>
            ) : null}

            <label className="grid gap-2">
              <span className="text-sm text-[var(--muted)]">Extraction Mode</span>
              <Select
                value={extractionMode}
                onChange={(event) =>
                  void changeExtractionMode(event.target.value as ExtractionMode)
                }
              >
                <option value="comment">Comment</option>
                <option value="post">Post</option>
                <option value="caption">Caption</option>
              </Select>
            </label>

            <label className="grid gap-2">
              <span className="text-sm text-[var(--muted)]">Extraction Config</span>
              <Select
                value={selectedExtractionConfigId}
                onChange={(event) => setSelectedExtractionConfigId(event.target.value)}
              >
                <option value="">Tanpa config tersimpan</option>
                {filteredExtractionConfigs.map((config) => (
                  <option key={config.id} value={config.id}>
                    {extractionConfigOptionLabel(config, filteredExtractionConfigs)}
                  </option>
                ))}
              </Select>
            </label>

            <div className="button-grid-two">
              <Button
                onClick={() => void openPage()}
                disabled={interactionDisabled || !sessionStatus?.has_browser}
              >
                Start Flow
              </Button>
              <Button
                variant="secondary"
                onClick={() => void refreshPreview()}
                disabled={interactionDisabled || !sessionStatus?.has_page}
              >
                Refresh Preview
              </Button>
              <Button
                variant="secondary"
                onClick={() => void changeCandidate("prev")}
                disabled={interactionDisabled || !sessionStatus?.has_page}
              >
                Kandidat Sebelumnya
              </Button>
              <Button
                variant="secondary"
                onClick={() => void changeCandidate("next")}
                disabled={interactionDisabled || !sessionStatus?.has_page}
              >
                Kandidat Berikutnya
              </Button>
            </div>
          </CardContent>
        </Card>

        <div className="separator-line" />

        <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
          <CardHeader className="gap-2 p-5">
            <CardTitle className="text-base">Extraction Config</CardTitle>
            <CardDescription>
              Pilih field tujuan dari tabel `social_contents` atau `social_comments`
              agar mapping ke database lebih rapi.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 p-5 pt-0">
            <label className="grid gap-2">
              <span className="text-sm text-[var(--muted)]">Nama Config</span>
              <Input
                value={configName}
                onChange={(event) => setConfigName(event.target.value)}
                placeholder="Mis. Profile Posts Default"
                readOnly={isSavedConfigSelected}
              />
            </label>

            <div className="grid gap-3 rounded-3xl border border-[rgba(29,107,79,0.08)] bg-[rgba(255,255,255,0.78)] p-3">
              {columnDrafts.length ? (
                columnDrafts.map((column, index) => (
                  <div
                    className="grid grid-cols-[20px_minmax(0,0.95fr)_minmax(0,1.35fr)] items-center gap-3"
                    key={column.sourcePath}
                  >
                    <Checkbox
                      checked={column.enabled}
                      onChange={(event) =>
                        updateColumnDraft(index, { enabled: event.target.checked })
                      }
                    />
                    <Input
                      className="h-11 border-[rgba(29,107,79,0.14)] bg-[rgba(216,236,227,0.32)] font-mono text-[13px] text-[var(--accent-ink)]"
                      value={column.sourcePath}
                      readOnly
                    />
                    <Select
                      className="h-11 border-[rgba(29,107,79,0.14)] bg-white text-sm"
                      value={column.label}
                      onChange={(event) => updateColumnDraft(index, { label: event.target.value })}
                    >
                      <option value="">Pilih field tujuan</option>
                      {EXTRACTION_FIELD_GROUPS.map((group) => (
                        <optgroup key={group.table} label={group.title}>
                          {extractionFieldOptions.filter(
                            (item) => item.table === group.table,
                          ).map((item) => (
                            <option key={`${item.table}.${item.column}`} value={item.column}>
                              {item.label} ({item.column})
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </Select>
                  </div>
                ))
              ) : (
                <p className="text-sm text-[var(--muted)]">
                  Kolom akan muncul setelah preview tabel tersedia.
                </p>
              )}
            </div>

            <div className={`grid gap-3 ${isSavedConfigSelected ? "grid-cols-2" : "grid-cols-1"}`}>
              <Button
                variant="secondary"
                onClick={() => void saveExtractionConfig()}
                disabled={interactionDisabled}
              >
                {isSavedConfigSelected ? "Update Config" : "Simpan Config"}
              </Button>
              {isSavedConfigSelected ? (
                <Button
                  variant="secondary"
                  onClick={() => void deleteSelectedConfig()}
                  disabled={interactionDisabled}
                >
                  Hapus Config
                </Button>
              ) : null}
            </div>
          </CardContent>
        </Card>

        <div className="separator-line" />

        <div className="section-copy">
          <h3>Navigasi Halaman</h3>
          <p>Cari kandidat tombol `next`, pilih salah satu, lalu klik untuk pindah halaman.</p>
        </div>

        <div className="button-grid-two">
          <Button variant="secondary" onClick={() => void loadNextButtons()} disabled={interactionDisabled}>
            Temukan Tombol Next
          </Button>
          <Select value={selectedNext} onChange={(event) => setSelectedNext(event.target.value)}>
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
          </Select>
          <Button variant="secondary" onClick={() => void applyNextButton()} disabled={interactionDisabled}>
            Pakai Selector Next
          </Button>
          <Button variant="secondary" onClick={() => void clickNext()} disabled={interactionDisabled}>
            Klik Next
          </Button>
        </div>

        <div className="separator-line" />

        <div className="section-copy">
          <h3>Scroll Otomatis</h3>
          <p>Mode lab untuk menambah preview hasil ekstraksi sambil scroll bertahap.</p>
        </div>

        <div className="delay-grid">
          <label className="grid gap-2">
            <span className="text-sm text-[var(--muted)]">Jeda Min (detik)</span>
            <Input value={minDelay} onChange={(event) => setMinDelay(event.target.value)} />
          </label>
          <label className="grid gap-2">
            <span className="text-sm text-[var(--muted)]">Jeda Max (detik)</span>
            <Input value={maxDelay} onChange={(event) => setMaxDelay(event.target.value)} />
          </label>
        </div>

        <div className="delay-grid">
          <label className="grid gap-2">
            <span className="text-sm text-[var(--muted)]">max_scroll</span>
            <Input value={maxScroll} onChange={(event) => setMaxScroll(event.target.value)} />
          </label>
          <label className="grid gap-2">
            <span className="text-sm text-[var(--muted)]">max_item</span>
            <Input value={maxItem} onChange={(event) => setMaxItem(event.target.value)} />
          </label>
        </div>

        <div className="button-grid-two">
          <Button onClick={() => void startAutoScroll()} disabled={interactionDisabled}>
            Mulai Scroll Otomatis
          </Button>
          <Button
            variant="secondary"
            onClick={stopAutoScroll}
            disabled={!autoScrollRunning}
          >
            Stop Scroll Otomatis
          </Button>
        </div>

        <label className="flex items-center gap-3 rounded-2xl border border-[rgba(29,107,79,0.08)] bg-white/65 px-4 py-3">
          <Checkbox
            checked={stopWhenStable}
            onChange={(event) => setStopWhenStable(event.target.checked)}
          />
          <span className="text-sm font-medium text-[var(--accent-ink)]">Stop saat data tidak bertambah</span>
        </label>

        <label className="grid gap-2">
          <span className="text-sm text-[var(--muted)]">Batas stagnan (putaran)</span>
          <Input
            value={stableRoundsLimit}
            onChange={(event) => setStableRoundsLimit(event.target.value)}
          />
        </label>

        <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
          <CardContent className="grid gap-2 p-4">
            <p className="status-label">Ringkasan</p>
            <pre className="summary-box">{renderSummary(preview)}</pre>
          </CardContent>
        </Card>

        <Card className="border-[rgba(29,107,79,0.08)] bg-white/70 shadow-none">
          <CardContent className="grid gap-2 p-4">
            <p className="status-label">Session</p>
            <p className="text-sm text-[var(--muted)]">
              {sessionStatus?.session_state_available
                ? "Storage state tersedia"
                : "Storage state belum tersedia"}
            </p>
            <p className="text-sm text-[var(--muted)]">Mode: {extractionMode}</p>
          </CardContent>
        </Card>
      </div>

      <div className="lab-content">
        <Card className="preview-panel">
          <CardHeader className="gap-2">
            <p className="content-label">Preview Tabel</p>
            <CardTitle className="content-title">{preview?.title || "Belum ada data"}</CardTitle>
            <p className="page-meta">
              {preview?.url || "-"} | kandidat {preview?.candidate_count ?? 0}
            </p>
          </CardHeader>
          <CardContent className="pt-0">
            <div className="table-shell table-shell-tall preview-table-shell">
              {preview?.columns?.length && preview?.rows?.length ? (
                <table className="data-table preview-data-table">
                  <thead>
                    <tr>
                      <th className="preview-row-number">No.</th>
                      {preview.columns.map((column) => (
                        <th key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((row, rowIndex) => (
                      <tr key={`${rowIndex}-${row.join("|")}`}>
                        <td className="preview-row-number">{rowIndex + 1}</td>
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
          </CardContent>
        </Card>

        <Card className="raw-panel">
          <CardHeader className="raw-header">
            <CardTitle>Raw Row Preview</CardTitle>
            <p>Payload mentah per baris untuk melihat field hasil ekstraksi.</p>
          </CardHeader>
          <CardContent className="pt-0">
            <pre className="raw-output raw-output-tall">
              {JSON.stringify(preview?.raw_rows || [], null, 2)}
            </pre>
          </CardContent>
        </Card>
      </div>
    </section>
  );
}
