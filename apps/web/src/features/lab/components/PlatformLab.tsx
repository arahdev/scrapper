import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  CheckCircleOutlined,
  DeleteOutlined,
  EyeOutlined,
  PlayCircleOutlined,
  RedoOutlined,
  ReloadOutlined,
  SearchOutlined,
  StopOutlined,
  VerticalAlignMiddleOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Descriptions,
  Flex,
  Form,
  Input,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tooltip,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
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

const { Paragraph, Text, Title } = Typography;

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

type PreviewRow = {
  key: string;
  index: number;
  values: string[];
};

const AUTO_SCROLL_PREVIEW_REFRESH_MS = 2500;
const PREVIEW_TABLE_BATCH_SIZE = 25;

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
  const [minDelay, setMinDelay] = useState("5");
  const [maxDelay, setMaxDelay] = useState("10");
  const [maxScroll, setMaxScroll] = useState("80");
  const [maxItem, setMaxItem] = useState("1000");
  const [stableRoundsLimit, setStableRoundsLimit] = useState("5");
  const [stopWhenStable, setStopWhenStable] = useState(true);
  const [autoScrollRunning, setAutoScrollRunning] = useState(false);
  const [busy, setBusy] = useState(false);
  const [visiblePreviewRowCount, setVisiblePreviewRowCount] = useState(PREVIEW_TABLE_BATCH_SIZE);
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

  const previewRows = useMemo<PreviewRow[]>(
    () =>
      (preview?.rows || []).map((row, rowIndex) => ({
        key: `${rowIndex}-${row.join("|")}`,
        index: rowIndex + 1,
        values: row,
      })),
    [preview?.rows],
  );

  const previewColumns = useMemo<ColumnsType<PreviewRow>>(() => {
    const columns: ColumnsType<PreviewRow> = [
      {
        title: "No.",
        dataIndex: "index",
        key: "index",
        width: 72,
        fixed: "left",
      },
    ];

    (preview?.columns || []).forEach((column, columnIndex) => {
      columns.push({
        title: column,
        key: `${column}-${columnIndex}`,
        render: (_, row) => row.values[columnIndex] || "",
      });
    });

    return columns;
  }, [preview?.columns]);

  const visiblePreviewRows = useMemo(
    () => previewRows.slice(0, visiblePreviewRowCount),
    [previewRows, visiblePreviewRowCount],
  );

  useEffect(() => {
    setVisiblePreviewRowCount(PREVIEW_TABLE_BATCH_SIZE);
  }, [previewRows]);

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

  function handlePreviewTableScroll(event: React.UIEvent<HTMLDivElement>) {
    const element = event.currentTarget;
    const threshold = 72;
    const reachedBottom =
      element.scrollTop + element.clientHeight >= element.scrollHeight - threshold;

    if (!reachedBottom) {
      return;
    }

    setVisiblePreviewRowCount((current) =>
      current >= previewRows.length
        ? current
        : Math.min(current + PREVIEW_TABLE_BATCH_SIZE, previewRows.length),
    );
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
    const resolvedTargetUrl = usesTargetAccount(extractionMode)
      ? selectedTarget?.target_url || ""
      : targetUrl.trim();
    if (!resolvedTargetUrl) {
      setStatus("Target URL wajib diisi.");
      return;
    }
    const data = await runAction("Menjalankan flow scraping dan memindai kandidat area...", () =>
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
        stop_after_no_new_items: stopWhenStable ? parsePositiveInteger(stableRoundsLimit, 5) : 9999,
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
    <section className="page-section">
      <Row gutter={[18, 18]}>
        <Col xs={24} xl={9}>
          <Flex vertical gap={18}>
            <Card className="panel-card">
              <Text className="eyebrow-text">Lab</Text>
              <Title level={3} style={{ marginTop: 8 }}>
                {platformDisplayLabel(platform)} Direct Scraping
              </Title>
              <Paragraph className="section-copy" style={{ marginBottom: 0 }}>
                Eksperimen selector, pagination, dan preview hasil ekstraksi dengan account aktif dari registry platform.
              </Paragraph>
            </Card>

            <Card
              className="panel-card"
              title="Browser Session"
              extra={
                <Space>
                  <Text type="secondary">Headless</Text>
                  <Switch checked={headless} onChange={setHeadless} />
                </Space>
              }
            >
              <Form layout="vertical">
                <Form.Item label={`${platformDisplayLabel(platform)} Account`}>
                  <Select
                    value={selectedAccountId || undefined}
                    placeholder="Pilih account"
                    options={validAccounts.map((account) => ({
                      value: account.id,
                      label: `${account.label}${account.username ? ` (@${account.username})` : ""}`,
                    }))}
                    onChange={(value) => void handleAccountChange(value)}
                  />
                </Form.Item>
              </Form>

              {!validAccounts.length ? (
                <Alert type="warning" showIcon message="Belum ada account dengan session VALID." style={{ marginBottom: 16 }} />
              ) : null}

              <Descriptions size="small" column={1} bordered style={{ marginBottom: 16 }}>
                <Descriptions.Item label="Account">
                  {selectedAccount
                    ? `${selectedAccount.label}${selectedAccount.username ? ` (@${selectedAccount.username})` : ""}`
                    : "belum dipilih"}
                </Descriptions.Item>
                <Descriptions.Item label="Session status">
                  {selectedAccount?.session_status || "UNKNOWN"}
                </Descriptions.Item>
                <Descriptions.Item label="Browser">
                  {sessionStatus?.has_browser ? "aktif" : "mati"}
                </Descriptions.Item>
                <Descriptions.Item label="Page">
                  {sessionStatus?.has_page ? "aktif" : "belum dibuka"}
                </Descriptions.Item>
                <Descriptions.Item label="Mode">
                  {sessionStatus?.headless ? "headless" : "headed"}
                </Descriptions.Item>
              </Descriptions>

              <Space wrap>
                <Button
                  type="primary"
                  onClick={() => void startChromium()}
                  disabled={interactionDisabled || Boolean(sessionStatus?.has_browser)}
                >
                  Start Chromium
                </Button>
                <Tooltip title="Stop Chromium">
                  <Button shape="circle" icon={<StopOutlined />} onClick={() => void stopChromium()} disabled={interactionDisabled || !sessionStatus?.has_browser} aria-label="Stop Chromium" />
                </Tooltip>
                <Tooltip title="Restart Chromium">
                  <Button shape="circle" icon={<RedoOutlined />} onClick={() => void restartChromium()} disabled={interactionDisabled || !sessionStatus?.has_browser} aria-label="Restart Chromium" />
                </Tooltip>
              </Space>
            </Card>

            <Alert type={labLocked ? "warning" : "info"} showIcon message={status} description={labLocked ? `Instagram Lab dikunci sementara karena masih ada ${activeJobCount} job aktif di Running Jobs.` : undefined} />

            <Card className="panel-card" title="Flow Setup">
              <Form layout="vertical">
                {usesTargetAccount(extractionMode) ? (
                  <Form.Item label="Target Account">
                    <Select
                      value={selectedTargetId || undefined}
                      placeholder="Pilih target account"
                      options={targets.map((target) => ({
                        value: String(target.id),
                        label: `${target.label} (@${target.username})`,
                      }))}
                      onChange={setSelectedTargetId}
                    />
                  </Form.Item>
                ) : (
                  <Form.Item label="Target URL">
                    <Input type="url" value={targetUrl} placeholder="https://example.com" onChange={(event) => setTargetUrl(event.target.value)} />
                  </Form.Item>
                )}

                {usesTargetAccount(extractionMode) && selectedTarget ? (
                  <Alert
                    type="info"
                    showIcon
                    message={`@${selectedTarget.username}`}
                    description={selectedTarget.target_url}
                    style={{ marginBottom: 16 }}
                  />
                ) : null}

                <Form.Item label="Extraction Mode">
                  <Select
                    value={extractionMode}
                    options={[
                      { value: "comment", label: "Comment" },
                      { value: "post", label: "Post" },
                      { value: "caption", label: "Caption" },
                      { value: "profile", label: "Profile" },
                    ]}
                    onChange={(value) => void changeExtractionMode(value as ExtractionMode)}
                  />
                </Form.Item>
                <Form.Item label="Extraction Config">
                    <Select
                      value={selectedExtractionConfigId || undefined}
                      placeholder="Tanpa config tersimpan"
                      options={filteredExtractionConfigs.map((config) => ({
                        value: config.id,
                        label: extractionConfigOptionLabel(config, filteredExtractionConfigs),
                      }))}
                      onChange={(value) => setSelectedExtractionConfigId(value || "")}
                      allowClear
                    />
                </Form.Item>
              </Form>

              <Flex vertical gap={12} className="lab-flow-actions">
                <Button
                  type="primary"
                  block
                  icon={<PlayCircleOutlined />}
                  onClick={() => void openPage()}
                  disabled={interactionDisabled || !sessionStatus?.has_browser}
                >
                  Start Flow
                </Button>
                <div className="lab-flow-secondary-actions">
                  <Tooltip title="Refresh Preview">
                    <Button
                      icon={<EyeOutlined />}
                      onClick={() => void refreshPreview()}
                      disabled={interactionDisabled || !sessionStatus?.has_page}
                    >
                      Refresh
                    </Button>
                  </Tooltip>
                  <Tooltip title="Scroll Sekali">
                    <Button
                      icon={<VerticalAlignMiddleOutlined />}
                      onClick={() => void scrollOnce()}
                      disabled={interactionDisabled || !sessionStatus?.has_page}
                    >
                      Scroll
                    </Button>
                  </Tooltip>
                  <Tooltip title="Kandidat Sebelumnya">
                    <Button
                      icon={<ArrowLeftOutlined />}
                      onClick={() => void changeCandidate("prev")}
                      disabled={interactionDisabled || !sessionStatus?.has_page}
                    >
                      Prev
                    </Button>
                  </Tooltip>
                  <Tooltip title="Kandidat Berikutnya">
                    <Button
                      icon={<ArrowRightOutlined />}
                      onClick={() => void changeCandidate("next")}
                      disabled={interactionDisabled || !sessionStatus?.has_page}
                    >
                      Next
                    </Button>
                  </Tooltip>
                </div>
              </Flex>
            </Card>

            <Card className="panel-card" title="Extraction Config">
              <Form layout="vertical">
                <Form.Item label="Nama Config">
                  <Input
                    value={configName}
                    placeholder="Mis. Profile Posts Default"
                    readOnly={isSavedConfigSelected}
                    onChange={(event) => setConfigName(event.target.value)}
                  />
                </Form.Item>
              </Form>

              <Flex vertical gap={12}>
                {columnDrafts.length ? (
                  columnDrafts.map((column, index) => (
                    <div className="lab-config-row" key={column.sourcePath}>
                      <Checkbox
                        checked={column.enabled}
                        onChange={(event) => updateColumnDraft(index, { enabled: event.target.checked })}
                        aria-label={`Aktifkan mapping untuk ${column.sourcePath}`}
                      />
                      <Input value={column.sourcePath} readOnly />
                      <Select
                        value={column.label || undefined}
                        placeholder="Pilih field tujuan"
                        onChange={(value) => updateColumnDraft(index, { label: value })}
                        options={EXTRACTION_FIELD_GROUPS.flatMap((group) =>
                          extractionFieldOptions
                            .filter((item) => item.table === group.table)
                            .map((item) => ({
                              label: `${group.title} • ${item.label} (${item.column})`,
                              value: item.column,
                            })),
                        )}
                      />
                    </div>
                  ))
                ) : (
                  <Alert type="info" showIcon message="Kolom akan muncul setelah preview tabel tersedia." />
                )}
              </Flex>

              <Space wrap style={{ marginTop: 16 }}>
                <Button onClick={() => void saveExtractionConfig()} disabled={interactionDisabled}>
                  {isSavedConfigSelected ? "Update Config" : "Simpan Config"}
                </Button>
                {isSavedConfigSelected ? (
                  <Tooltip title="Hapus Config">
                    <Button danger shape="circle" icon={<DeleteOutlined />} onClick={() => void deleteSelectedConfig()} disabled={interactionDisabled} aria-label="Hapus Config" />
                  </Tooltip>
                ) : null}
              </Space>
            </Card>

            <Card className="panel-card" title="Navigasi Halaman">
              <Paragraph className="section-copy">
                Cari kandidat tombol <span className="inline-code">next</span>, pilih salah satu, lalu klik untuk pindah halaman.
              </Paragraph>
              <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                <Space wrap>
                  <Tooltip title="Temukan Tombol Next">
                    <Button shape="circle" icon={<SearchOutlined />} onClick={() => void loadNextButtons()} disabled={interactionDisabled} aria-label="Temukan Tombol Next" />
                  </Tooltip>
                  <Tooltip title="Pakai Selector Next">
                    <Button shape="circle" icon={<CheckCircleOutlined />} onClick={() => void applyNextButton()} disabled={interactionDisabled} aria-label="Pakai Selector Next" />
                  </Tooltip>
                  <Tooltip title="Klik Next">
                    <Button shape="circle" icon={<ArrowRightOutlined />} onClick={() => void clickNext()} disabled={interactionDisabled} aria-label="Klik Next" />
                  </Tooltip>
                </Space>
                <Select
                  value={selectedNext || undefined}
                  placeholder={nextButtons.length ? "Pilih selector next" : "Belum ada selector next"}
                  options={nextButtons.map((item) => ({
                    value: item.selector || "",
                    label: `${item.text || "(tanpa teks)"} | ${item.selector || ""}`,
                  }))}
                  onChange={setSelectedNext}
                />
              </Space>
            </Card>

            <Card className="panel-card" title="Scroll Otomatis">
              <Paragraph className="section-copy">
                Mode lab untuk menambah preview hasil ekstraksi sambil scroll bertahap.
              </Paragraph>
              <Form layout="vertical">
                <Row gutter={[12, 0]}>
                  <Col span={12}>
                    <Form.Item label="Jeda Min (detik)">
                      <Input value={minDelay} onChange={(event) => setMinDelay(event.target.value)} />
                    </Form.Item>
                  </Col>
                  <Col span={12}>
                    <Form.Item label="Jeda Max (detik)">
                      <Input value={maxDelay} onChange={(event) => setMaxDelay(event.target.value)} />
                    </Form.Item>
                  </Col>
                  <Col span={12}>
                    <Form.Item label="max_scroll">
                      <Input value={maxScroll} onChange={(event) => setMaxScroll(event.target.value)} />
                    </Form.Item>
                  </Col>
                  <Col span={12}>
                    <Form.Item label="max_item">
                      <Input value={maxItem} onChange={(event) => setMaxItem(event.target.value)} />
                    </Form.Item>
                  </Col>
                </Row>
              </Form>

              <Space wrap style={{ marginBottom: 16 }}>
                <Button type="primary" onClick={() => void startAutoScroll()} disabled={interactionDisabled}>
                  Mulai Scroll Otomatis
                </Button>
                <Tooltip title="Stop Scroll Otomatis">
                  <Button shape="circle" icon={<StopOutlined />} onClick={stopAutoScroll} disabled={!autoScrollRunning} aria-label="Stop Scroll Otomatis" />
                </Tooltip>
              </Space>

              <Flex align="center" gap={12} style={{ marginBottom: 16 }}>
                <Switch checked={stopWhenStable} onChange={setStopWhenStable} />
                <Text>Stop saat data tidak bertambah</Text>
              </Flex>

              <Form layout="vertical">
                <Form.Item label="Batas stagnan (putaran)" style={{ marginBottom: 16 }}>
                  <Input value={stableRoundsLimit} onChange={(event) => setStableRoundsLimit(event.target.value)} />
                </Form.Item>
              </Form>

              <Card className="soft-panel" size="small" title="Ringkasan">
                <pre className="summary-box">{renderSummary(preview)}</pre>
              </Card>

              <Card className="soft-panel" size="small" title="Session" style={{ marginTop: 16 }}>
                <Paragraph className="section-copy" style={{ marginBottom: 6 }}>
                  {sessionStatus?.session_state_available ? "Storage state tersedia" : "Storage state belum tersedia"}
                </Paragraph>
                <Paragraph className="section-copy" style={{ marginBottom: 0 }}>
                  Mode: {extractionMode}
                </Paragraph>
              </Card>
            </Card>
          </Flex>
        </Col>

        <Col xs={24} xl={15}>
          <Flex vertical gap={18}>
            <Card className="panel-card" title="Preview Tabel">
              <Paragraph className="section-copy">
                {preview?.url || "-"} | kandidat {preview?.candidate_count ?? 0}
              </Paragraph>
              <div className="preview-table-scroll" onScroll={handlePreviewTableScroll}>
                <Table<PreviewRow>
                  rowKey="key"
                  columns={previewColumns}
                  dataSource={visiblePreviewRows}
                  locale={{ emptyText: "Belum ada hasil preview." }}
                  pagination={false}
                  scroll={{ x: true }}
                />
              </div>
              {visiblePreviewRowCount < previewRows.length ? (
                <Paragraph className="section-copy" style={{ marginTop: 12 }}>
                  Menampilkan {visiblePreviewRows.length} dari {previewRows.length} baris. Scroll ke bawah untuk memuat lebih banyak.
                </Paragraph>
              ) : null}
            </Card>

            <Card className="panel-card" title="Raw Row Preview">
              <pre className="raw-output">{JSON.stringify(preview?.raw_rows || [], null, 2)}</pre>
            </Card>
          </Flex>
        </Col>
      </Row>
    </section>
  );
}
