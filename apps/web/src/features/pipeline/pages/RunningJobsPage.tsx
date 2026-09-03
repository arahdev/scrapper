import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, Col, Descriptions, Flex, Form, Input, Modal, Row, Select, Space, Statistic, Switch, Table, Tabs, Tag, Tooltip, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  CopyOutlined,
  EyeOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  RedoOutlined,
  ReloadOutlined,
  RetweetOutlined,
  SettingOutlined,
  SyncOutlined,
} from "@ant-design/icons";

import type {
  ExtractionJobDetail,
  ExtractionJobDetailList,
  ExtractionConfig,
  PipelineCycleSummary,
  PipelineScheduleMode,
  PipelineScheduleUpdatePayload,
  PipelineStatus,
  PipelineStatusMode,
  PlatformName,
  SocialAccount,
  SocialPlatform,
  SocialTargetAccount,
  WorkerPoolSessionStatus,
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
import StatDonutChart from "../../../components/charts/StatDonutChart";

const { Paragraph, Text, Title } = Typography;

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
  activeTargetCount: number;
  selectedTargetAccountIds: string[];
  onSelectedTargetAccountsChange: (value: string[]) => void;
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
  isUpdatingSchedule: boolean;
  onExecuteAction: (action: ActionKind) => Promise<void>;
  onUpdateSchedule: (payload: PipelineScheduleUpdatePayload) => Promise<void>;
  onSync: () => Promise<void>;
  workerBrowserStatus: "online" | "stopped";
  workerRuntimeLabel: string;
  workerSessionBusy: boolean;
  onRefreshWorkerSession: () => Promise<void>;
  onRestartWorkerBrowserSession: () => Promise<void>;
  workerSession: WorkerSessionStatus | null;
  workerPoolSessions: WorkerPoolSessionStatus[];
  workerSessionApiUnavailable: boolean;
  effectivePipelineMode: PipelineStatusMode;
  pipelineStatus: PipelineStatus | null;
  statusMessage: string | null;
  pipelineApiUnavailable: boolean;
  selectedExecution: RecentJobRow | null;
  selectedExecutionJobs: ExtractionJobDetailList | null;
  recentCycleSummaries: PipelineCycleSummary[];
  recentJobRows: RecentJobRow[];
  isExecutionHistoryAutoRefreshing: boolean;
  onSelectExecutionJob: (jobId: string) => void;
  onRefreshExecutionDetail: (jobId: string, page?: number) => Promise<void>;
  onSelectedExecutionJobsPageChange: (page: number) => void;
  onRetryJob: (jobId: string) => Promise<void>;
  onCopyError: (message: string | null) => Promise<void>;
};

function renderStatusTag(status: string) {
  const normalized = status.toLowerCase();
  if (normalized.includes("success") || normalized === "succeeded" || normalized === "valid") {
    return <Tag color="success">{status}</Tag>;
  }
  if (normalized.includes("run") || normalized.includes("auto")) {
    return <Tag color="processing">{status}</Tag>;
  }
  if (normalized.includes("fail") || normalized.includes("error")) {
    return <Tag color="error">{status}</Tag>;
  }
  if (normalized.includes("queue") || normalized.includes("pending")) {
    return <Tag>{status}</Tag>;
  }
  return <Tag color="default">{status}</Tag>;
}

function normalizeScheduleTimes(values: string[]): string[] {
  const normalized = values
    .flatMap((value) => value.split(","))
    .map((value) => value.trim())
    .filter(Boolean);
  return Array.from(new Set(normalized)).sort();
}

function buildJobColumns(
  selectedJobId: string,
  onViewDetail: (jobId: string) => void,
  onRetryJob: (jobId: string) => Promise<void>,
  onCopyError: (message: string | null) => Promise<void>,
): ColumnsType<RecentJobRow> {
  return [
    {
      title: "Time",
      dataIndex: "started_at",
      key: "started_at",
      render: (_, job) => formatDate(job.started_at || job.finished_at),
    },
    {
      title: "Execution Type",
      dataIndex: "execution_type",
      key: "execution_type",
    },
    {
      title: "Job Type",
      dataIndex: "job_type",
      key: "job_type",
    },
    {
      title: "Target Account",
      dataIndex: "target_account",
      key: "target_account",
      render: (value: string | null) => <span className="table-cell-wrap">{value || "-"}</span>,
    },
    {
      title: "Assigned Worker",
      dataIndex: "assigned_worker",
      key: "assigned_worker",
      render: (value: string | null | undefined) => <span className="table-cell-wrap">{value || "-"}</span>,
    },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      render: (value: string) => renderStatusTag(value),
    },
    {
      title: "Found",
      key: "found",
      render: (_, job) => {
        const progress = flattenStageProgress(job.stage_progress);
        return job.found ?? progress.found ?? "-";
      },
    },
    {
      title: "New",
      key: "new",
      render: (_, job) => {
        const progress = flattenStageProgress(job.stage_progress);
        return job.new ?? progress.new ?? "-";
      },
    },
    {
      title: "Processed",
      key: "processed",
      render: (_, job) => {
        const progress = flattenStageProgress(job.stage_progress);
        return job.processed ?? progress.processed ?? "-";
      },
    },
    {
      title: "Failed",
      key: "failed",
      render: (_, job) => {
        const progress = flattenStageProgress(job.stage_progress);
        return job.failed ?? progress.failed ?? "-";
      },
    },
    {
      title: "Duration",
      key: "duration",
      render: (_, job) => job.duration || formatDurationFromDates(job.started_at, job.finished_at),
    },
    {
      title: "Action",
      key: "action",
      render: (_, job) => (
        <Space wrap>
          <Button
            type={selectedJobId === job.job_id ? "primary" : "default"}
            icon={<EyeOutlined />}
            onClick={() => onViewDetail(job.job_id)}
          >
            {selectedJobId === job.job_id ? "Viewing" : "View"}
          </Button>
          <Tooltip title="Retry Job">
            <Button shape="circle" icon={<RetweetOutlined />} onClick={() => void onRetryJob(job.job_id)} aria-label="Retry Job" />
          </Tooltip>
          <Tooltip title="Copy Error">
            <Button shape="circle" icon={<CopyOutlined />} onClick={() => void onCopyError(job.error_message)} aria-label="Copy Error" />
          </Tooltip>
        </Space>
      ),
    },
  ];
}

function buildCycleColumns(): ColumnsType<PipelineCycleSummary> {
  return [
    {
      title: "Started",
      dataIndex: "started_at",
      key: "started_at",
      render: (value: string | null) => formatDate(value),
    },
    {
      title: "Execution Type",
      dataIndex: "execution_type",
      key: "execution_type",
    },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      render: (value: string) => renderStatusTag(value),
    },
    {
      title: "Target Runs",
      dataIndex: "target_runs",
      key: "target_runs",
    },
    {
      title: "Global Jobs",
      dataIndex: "global_jobs",
      key: "global_jobs",
    },
    {
      title: "Executions",
      dataIndex: "total_executions",
      key: "total_executions",
    },
    {
      title: "Found",
      dataIndex: "found",
      key: "found",
    },
    {
      title: "New",
      dataIndex: "new",
      key: "new",
    },
    {
      title: "Processed",
      dataIndex: "processed",
      key: "processed",
    },
    {
      title: "Failed",
      dataIndex: "failed",
      key: "failed",
    },
    {
      title: "Duration",
      key: "duration",
      render: (_, cycle) => cycle.duration || formatDurationFromDates(cycle.started_at, cycle.finished_at),
    },
  ];
}

function buildExtractionJobColumns(): ColumnsType<ExtractionJobDetail> {
  return [
    {
      title: "Job Type",
      dataIndex: "job_type",
      key: "job_type",
    },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      render: (value: string) => renderStatusTag(value),
    },
    {
      title: "Assigned Worker",
      dataIndex: "assigned_worker",
      key: "assigned_worker",
      render: (value: string | null | undefined) => <span className="table-cell-wrap">{value || "-"}</span>,
    },
    {
      title: "Started At",
      dataIndex: "started_at",
      key: "started_at",
      render: (value: string | null) => formatDate(value),
    },
    {
      title: "Finished At",
      dataIndex: "finished_at",
      key: "finished_at",
      render: (value: string | null) => formatDate(value),
    },
    {
      title: "Duration",
      key: "duration",
      render: (_, job) => job.duration || formatDurationFromDates(job.started_at, job.finished_at),
    },
  ];
}

export default function RunningJobsPage({
  activePlatform,
  platforms,
  healthStatus,
  stats,
  selectedAccountId,
  validAccounts,
  onSelectAccount,
  activeTargetCount,
  selectedTargetAccountIds,
  onSelectedTargetAccountsChange,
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
  isUpdatingSchedule,
  onExecuteAction,
  onUpdateSchedule,
  onSync,
  workerBrowserStatus,
  workerRuntimeLabel,
  workerSessionBusy,
  onRefreshWorkerSession,
  onRestartWorkerBrowserSession,
  workerSession,
  workerPoolSessions,
  workerSessionApiUnavailable,
  effectivePipelineMode,
  pipelineStatus,
  statusMessage,
  pipelineApiUnavailable,
  selectedExecution,
  selectedExecutionJobs,
  recentCycleSummaries,
  recentJobRows,
  isExecutionHistoryAutoRefreshing,
  onSelectExecutionJob,
  onRefreshExecutionDetail,
  onSelectedExecutionJobsPageChange,
  onRetryJob,
  onCopyError,
}: RunningJobsPageProps) {
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [isScheduleModalOpen, setIsScheduleModalOpen] = useState(false);
  const [scheduleMode, setScheduleMode] = useState<PipelineScheduleMode>("interval");
  const [scheduleIntervalHours, setScheduleIntervalHours] = useState("6");
  const [scheduleFixedTimes, setScheduleFixedTimes] = useState<string[]>([]);
  const [scheduleFormError, setScheduleFormError] = useState<string | null>(null);
  const [selectedWorkerTab, setSelectedWorkerTab] = useState<string>("");
  const selectedJobId = isDetailModalOpen ? selectedExecution?.job_id || "" : "";

  const chartData = useMemo(
    () => [
      { label: "Queued", value: stats.queued, color: "#8aa098" },
      { label: "Running", value: stats.running, color: "#1d6b4f" },
      { label: "Failed", value: stats.failed, color: "#b0412c" },
      { label: "Targets", value: activeTargetCount, color: "#d5a55a" },
    ],
    [activeTargetCount, stats.failed, stats.queued, stats.running],
  );

  const jobColumns = useMemo(
    () => buildJobColumns(selectedJobId, handleViewDetail, onRetryJob, onCopyError),
    [selectedJobId, onRetryJob, onCopyError],
  );

  const cycleColumns = useMemo(() => buildCycleColumns(), []);
  const extractionJobColumns = useMemo(() => buildExtractionJobColumns(), []);
  const effectiveWorkerTabKey = useMemo(() => {
    if (selectedWorkerTab && workerPoolSessions.some((item) => item.worker_url === selectedWorkerTab)) {
      return selectedWorkerTab;
    }
    return workerPoolSessions[0]?.worker_url || "";
  }, [selectedWorkerTab, workerPoolSessions]);
  const selectedWorkerRuntime = useMemo(
    () => workerPoolSessions.find((item) => item.worker_url === effectiveWorkerTabKey) || null,
    [effectiveWorkerTabKey, workerPoolSessions],
  );
  const selectedWorkerName =
    selectedWorkerRuntime?.worker_name ||
    workerSession?.worker_name ||
    "Primary worker";

  function handleViewDetail(jobId: string) {
    onSelectExecutionJob(jobId);
    setIsDetailModalOpen(true);
  }

  useEffect(() => {
    if (!isScheduleModalOpen) {
      return;
    }
    setScheduleMode(pipelineStatus?.schedule_mode || "interval");
    setScheduleIntervalHours(String(pipelineStatus?.schedule_interval_hours || 6));
    setScheduleFixedTimes(pipelineStatus?.schedule_fixed_times || []);
    setScheduleFormError(null);
  }, [isScheduleModalOpen, pipelineStatus]);

  async function handleScheduleSubmit() {
    const fixedTimes = normalizeScheduleTimes(scheduleFixedTimes);
    const intervalHours = Number(scheduleIntervalHours);
    if (!Number.isInteger(intervalHours) || intervalHours < 1) {
      setScheduleFormError("Interval hours minimal 1.");
      return;
    }
    if (scheduleMode === "fixed_time") {
      if (!fixedTimes.length) {
        setScheduleFormError("Fixed Time membutuhkan minimal satu jam eksekusi.");
        return;
      }
      const invalidTime = fixedTimes.find((value) => !/^\d{2}:\d{2}$/.test(value));
      if (invalidTime) {
        setScheduleFormError(`Format jam tidak valid: ${invalidTime}`);
        return;
      }
    }
    try {
      await onUpdateSchedule({
        schedule_mode: scheduleMode,
        schedule_interval_hours: intervalHours,
        schedule_fixed_times: scheduleMode === "fixed_time" ? fixedTimes : [],
      });
      setIsScheduleModalOpen(false);
    } catch (error) {
      setScheduleFormError(error instanceof Error ? error.message : String(error));
    }
  }

  return (
    <>
      <section className="page-section">
        <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
          <div>
            <Text className="eyebrow-text">Overview</Text>
            <Title level={3} className="section-title">
              Pipeline status and run control
            </Title>
          </div>
          <Paragraph className="section-copy">
            Pisahkan kebutuhan manual testing dengan scheduler. Run Once fokus ke satu target,
            sedangkan Auto Pipeline memproses semua target aktif.
          </Paragraph>
        </Flex>

        <Row gutter={[16, 16]}>
          <Col xs={24} sm={12} xl={6}>
            <Card className="panel-card metric-card">
              <Statistic title="Queued" value={stats.queued} suffix={<Text type="secondary">job</Text>} />
              <Paragraph className="section-copy">Menunggu dieksekusi</Paragraph>
            </Card>
          </Col>
          <Col xs={24} sm={12} xl={6}>
            <Card className="panel-card metric-card">
              <Statistic title="Running" value={stats.running} suffix={<Text type="secondary">job</Text>} />
              <Paragraph className="section-copy">Sedang diproses worker</Paragraph>
            </Card>
          </Col>
          <Col xs={24} sm={12} xl={6}>
            <Card className="panel-card metric-card">
              <Statistic title="Active Targets" value={activeTargetCount} />
              <Paragraph className="section-copy">Target aktif di registry</Paragraph>
            </Card>
          </Col>
          <Col xs={24} sm={12} xl={6}>
            <Card className="panel-card metric-card alert">
              <Statistic title="Failed" value={stats.failed} />
              <Paragraph className="section-copy">Perlu investigasi</Paragraph>
            </Card>
          </Col>
        </Row>
      </section>

      <section className="page-section">
        <Row gutter={[18, 18]}>
          <Col xs={24} xl={15}>
            <Card
              className="panel-card"
              title={
                <Flex justify="space-between" align="center" wrap gap={12}>
                  <div>
                    <Text className="eyebrow-text">Command Center</Text>
                    <Title level={4} style={{ margin: "8px 0 0" }}>
                      {platformLabel(activePlatform, platforms)} Operational Workspace
                    </Title>
                  </div>
                  {renderStatusTag(healthStatus || "loading")}
                </Flex>
              }
            >
              <Flex vertical gap={16}>
                <div className="soft-block">
                  <Text className="eyebrow-text">Execution Context</Text>
                  <Form layout="vertical">
                    <Form.Item label={`${platformLabel(activePlatform, platforms)} Account`} style={{ marginBottom: 0 }}>
                      <Select
                        value={selectedAccountId || undefined}
                        placeholder="Pilih account"
                        options={validAccounts.map((account) => ({
                          value: account.id,
                          label: `${account.label}${account.username ? ` (@${account.username})` : ""}`,
                        }))}
                        onChange={(value) => void onSelectAccount(value)}
                      />
                    </Form.Item>
                  </Form>
                  {!validAccounts.length ? (
                    <Alert
                      style={{ marginTop: 12 }}
                      type="warning"
                      showIcon
                      message="Belum ada account dengan session VALID. Selesaikan login dulu di menu Auth."
                    />
                  ) : null}
                </div>

                <div className="soft-block">
                  <Text className="eyebrow-text">Target Selection</Text>
                  <Form layout="vertical">
                    <Form.Item label="Registered Target Accounts" style={{ marginBottom: 8 }}>
                      <Select
                        mode="multiple"
                        value={selectedTargetAccountIds}
                        placeholder="Pilih satu atau lebih target account"
                        options={targetAccounts.map((target) => ({
                          value: String(target.id),
                          label: `${target.label} (@${target.username})`,
                        }))}
                        onChange={onSelectedTargetAccountsChange}
                      />
                    </Form.Item>
                    <Text type="secondary">
                      {selectedTargetAccountIds.length
                        ? `Selected targets: ${selectedTargetAccountIds.length} dari ${activeTargetCount} active target(s).`
                        : "Belum ada target yang dipilih."}
                    </Text>
                    {pipelineTargetUrl ? <Text type="secondary">Effective Target: {pipelineTargetUrl}</Text> : null}
                  </Form>
                </div>

                <div className="soft-block">
                  <Text className="eyebrow-text">Crawl Strategy</Text>
                  {selectedTargetAccountIds.length !== 1 ? (
                    <Alert
                      type="info"
                      showIcon
                      message="Crawl mode akan dideteksi per target account. Jika target yang dipilih campuran, batch ini bisa berisi initial dan incremental crawl sekaligus."
                    />
                  ) : (
                    <Flex vertical gap={8}>
                      <Descriptions size="small" column={1} bordered>
                        <Descriptions.Item label="Detected mode">
                          {specificTargetCrawlMode}
                        </Descriptions.Item>
                      </Descriptions>
                      <Text type="secondary">
                        Initial atau incremental ditentukan dari riwayat crawl target account,
                        bukan dari urutan klik run pertama atau kedua.
                      </Text>
                      {!hasLastCrawledAtField ? (
                        <Alert
                          type="warning"
                          showIcon
                          message="`last_crawled_at` belum tersedia di response target account, jadi mode ini masih estimasi di frontend."
                        />
                      ) : null}
                    </Flex>
                  )}
                </div>

                <Row gutter={[16, 16]}>
                  <Col xs={24} lg={12}>
                    <Card className="soft-panel" title="Crawl Controls">
                      <Form layout="vertical" className="inline-field-form">
                        <Form.Item label="max_scroll" className="inline-field-item">
                          <Input value={maxScroll} inputMode="numeric" onChange={(event) => onMaxScrollChange(event.target.value)} />
                        </Form.Item>
                        <Form.Item label="stop_after_no_new_items" className="inline-field-item" style={{ marginBottom: 0 }}>
                          <Input
                            value={stopAfterNoNew}
                            inputMode="numeric"
                            onChange={(event) => onStopAfterNoNewChange(event.target.value)}
                          />
                        </Form.Item>
                      </Form>
                    </Card>
                  </Col>
                  <Col xs={24} lg={12}>
                    <Card className="soft-panel" title="Delay">
                      <Form layout="vertical" className="inline-field-form">
                        <Form.Item label="min_delay" className="inline-field-item">
                          <Input value={minDelay} inputMode="numeric" onChange={(event) => onMinDelayChange(event.target.value)} />
                        </Form.Item>
                        <Form.Item label="max_delay" className="inline-field-item" style={{ marginBottom: 0 }}>
                          <Input value={maxDelay} inputMode="numeric" onChange={(event) => onMaxDelayChange(event.target.value)} />
                        </Form.Item>
                      </Form>
                    </Card>
                  </Col>
                  <Col xs={24} lg={12}>
                    <Card className="soft-panel" title="Initial Crawl">
                      <Form layout="vertical" className="inline-field-form">
                        <Form.Item label="max_posts" className="inline-field-item" style={{ marginBottom: 0 }}>
                          <Input
                            value={initialMaxPosts}
                            inputMode="numeric"
                            onChange={(event) => onInitialMaxPostsChange(event.target.value)}
                          />
                        </Form.Item>
                      </Form>
                    </Card>
                  </Col>
                  <Col xs={24} lg={12}>
                    <Card className="soft-panel" title="Incremental Crawl">
                      <Form layout="vertical" className="inline-field-form">
                        <Form.Item label="max_posts" className="inline-field-item" style={{ marginBottom: 0 }}>
                          <Input
                            value={incrementalMaxPosts}
                            inputMode="numeric"
                            onChange={(event) => onIncrementalMaxPostsChange(event.target.value)}
                          />
                        </Form.Item>
                      </Form>
                    </Card>
                  </Col>
                </Row>

                <div className="soft-block">
                  <Text className="eyebrow-text">Stage Config</Text>
                  <Form layout="vertical" className="stage-config-form">
                    <Form.Item
                      className="stage-config-item"
                      label={
                        <Flex vertical gap={2} className="stage-config-label">
                          <span>Job 1: Discover Profile Posts</span>
                          <Text type="secondary">Expected mode: post</Text>
                        </Flex>
                      }
                    >
                      <Select
                        value={selectedDiscoverConfigId || undefined}
                        placeholder="Pilih config discover"
                        options={discoverConfigs.map((config) => ({
                          value: config.id,
                          label: extractionConfigOptionLabel(config, discoverConfigs),
                        }))}
                        onChange={onSelectedDiscoverConfigIdChange}
                      />
                    </Form.Item>
                    <Form.Item
                      className="stage-config-item"
                      label={
                        <Flex vertical gap={2} className="stage-config-label">
                          <span>Job 2: Extract Post Detail / Caption</span>
                          <Text type="secondary">Expected mode: caption</Text>
                        </Flex>
                      }
                    >
                      <Select
                        value={selectedCaptionConfigId || undefined}
                        placeholder="Pilih config caption"
                        options={captionConfigs.map((config) => ({
                          value: config.id,
                          label: extractionConfigOptionLabel(config, captionConfigs),
                        }))}
                        onChange={onSelectedCaptionConfigIdChange}
                      />
                    </Form.Item>
                    <Form.Item
                      className="stage-config-item"
                      label={
                        <Flex vertical gap={2} className="stage-config-label">
                          <span>Job 3: Extract Post Comments</span>
                          <Text type="secondary">Expected mode: comment</Text>
                        </Flex>
                      }
                      style={{ marginBottom: 12 }}
                    >
                      <Select
                        value={selectedCommentsConfigId || undefined}
                        placeholder="Pilih config comments"
                        disabled={!runCommentStage}
                        options={commentConfigs.map((config) => ({
                          value: config.id,
                          label: extractionConfigOptionLabel(config, commentConfigs),
                        }))}
                        onChange={onSelectedCommentsConfigIdChange}
                      />
                    </Form.Item>
                    <Flex align="center" gap={12}>
                      <Switch checked={runCommentStage} onChange={onRunCommentStageChange} />
                      <Text>Aktifkan stage comments</Text>
                    </Flex>
                  </Form>
                </div>

                <div className="soft-block dashed">
                  <Text className="eyebrow-text">Action</Text>
                  <Paragraph className="section-copy">
                    Manual dan Auto sekarang memakai daftar target yang sama. Pilih satu atau lebih
                    target, lalu action akan dijalankan ke semua target terpilih.
                  </Paragraph>
                  <Space wrap>
                    <Button
                      type="primary"
                      loading={isSubmitting}
                      icon={<PlayCircleOutlined />}
                      onClick={() => void onExecuteAction("discover-once")}
                    >
                      Run Discover Once
                    </Button>
                    <Button loading={isSubmitting} onClick={() => void onExecuteAction("full-pipeline-once")}>
                      Run Full Pipeline Once
                    </Button>
                    <Button loading={isSubmitting} icon={<SyncOutlined />} onClick={() => void onExecuteAction("start-auto")}>
                      Start Auto Pipeline
                    </Button>
                    <Button loading={isSubmitting} icon={<PauseCircleOutlined />} onClick={() => void onExecuteAction("stop-auto")}>
                      Stop Auto Pipeline
                    </Button>
                    <Tooltip title="Sync">
                      <Button shape="circle" loading={isSubmitting} icon={<ReloadOutlined />} onClick={() => void onSync()} aria-label="Sync" />
                    </Tooltip>
                  </Space>
                </div>
              </Flex>
            </Card>
          </Col>

          <Col xs={24} xl={9}>
            <Flex vertical gap={18}>
              <Card className="panel-card" title="Execution Snapshot">
                <StatDonutChart data={chartData} />
              </Card>

              <Card className="panel-card" title="Worker Session">
                <Space wrap style={{ marginBottom: 16 }}>
                  <Tag color={workerBrowserStatus === "online" ? "success" : "default"}>{workerRuntimeLabel}</Tag>
                  <Tooltip title="Refresh Session">
                    <Button shape="circle" loading={workerSessionBusy} icon={<ReloadOutlined />} onClick={() => void onRefreshWorkerSession()} aria-label="Refresh Session" />
                  </Tooltip>
                  <Tooltip title="Restart Browser">
                    <Button
                      shape="circle"
                      loading={workerSessionBusy}
                      icon={<RedoOutlined />}
                      disabled={!selectedAccountId}
                      onClick={() => void onRestartWorkerBrowserSession()}
                      aria-label="Restart Browser"
                    />
                  </Tooltip>
                </Space>
                <Alert
                  style={{ marginBottom: 16 }}
                  type="info"
                  showIcon
                  message={`Backend queue: ${stats.queued} queued, ${stats.running} running.`}
                  description="Queued/running di sini merepresentasikan orchestration queue pada backend/Celery. Tabel worker di bawah menunjukkan runtime state dan queue depth internal masing-masing worker."
                />
                <Descriptions size="small" column={1} bordered>
                  <Descriptions.Item label="Worker name">
                    {selectedWorkerName}
                  </Descriptions.Item>
                  <Descriptions.Item label="Selected worker state">
                    {selectedWorkerRuntime?.available === false
                      ? "unavailable"
                      : selectedWorkerRuntime?.worker_busy
                        ? "busy"
                        : "idle"}
                    {selectedWorkerRuntime && (selectedWorkerRuntime.worker_queue_depth || 0) > 1
                      ? ` | queued ${selectedWorkerRuntime.worker_queued_tasks ?? 0}`
                      : ""}
                  </Descriptions.Item>
                  <Descriptions.Item label="Current action">
                    {selectedWorkerRuntime?.worker_current_action || selectedWorkerRuntime?.error || "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Action started">
                    {formatDate(selectedWorkerRuntime?.worker_action_started_at || null)}
                  </Descriptions.Item>
                  <Descriptions.Item label="Last completed">
                    {formatDate(selectedWorkerRuntime?.worker_last_completed_at || null)}
                  </Descriptions.Item>
                  <Descriptions.Item label="Last worker error">
                    {selectedWorkerRuntime?.worker_last_error || selectedWorkerRuntime?.error || "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Browser">
                    {selectedWorkerRuntime?.has_browser ? "Open" : "Closed"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Context">
                    {selectedWorkerRuntime?.has_context ? "Ready" : "None"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Page">
                    {selectedWorkerRuntime?.has_page ? "Attached" : "None"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Headless">
                    {selectedWorkerRuntime?.headless != null ? String(selectedWorkerRuntime.headless) : "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Extraction mode">
                    {selectedWorkerRuntime?.extraction_mode || "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Candidate count">
                    {selectedWorkerRuntime?.candidate_count ?? "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Storage state">
                    <span className="table-cell-wrap">{selectedWorkerRuntime?.storage_state_path || "-"}</span>
                  </Descriptions.Item>
                  <Descriptions.Item label="URL">
                    <span className="table-cell-wrap">{selectedWorkerRuntime?.url || "-"}</span>
                  </Descriptions.Item>
                  <Descriptions.Item label="Title">
                    <span className="table-cell-wrap">{selectedWorkerRuntime?.title || "-"}</span>
                  </Descriptions.Item>
                </Descriptions>
                <Tabs
                  activeKey={effectiveWorkerTabKey}
                  onChange={setSelectedWorkerTab}
                  style={{ marginTop: 16 }}
                  items={workerPoolSessions.map((row) => ({
                    key: row.worker_url,
                    label: row.worker_name || row.worker_url,
                  }))}
                />
                <Table<WorkerPoolSessionStatus>
                  size="small"
                  rowKey={(record) => record.worker_url}
                  pagination={false}
                  style={{ marginTop: 16 }}
                  dataSource={workerPoolSessions}
                  columns={[
                    {
                      title: "Worker",
                      key: "worker",
                      render: (_, row) => (
                        <span className="table-cell-wrap">{row.worker_name || row.worker_url}</span>
                      ),
                    },
                    {
                      title: "State",
                      key: "state",
                      render: (_, row) =>
                        row.available
                          ? row.worker_busy
                            ? "busy"
                            : "idle"
                          : "unavailable",
                    },
                    {
                      title: "Worker Queue Depth",
                      key: "queue",
                      render: (_, row) => row.worker_queue_depth ?? "-",
                    },
                    {
                      title: "Action",
                      key: "action",
                      render: (_, row) => (
                        <span className="table-cell-wrap">
                          {row.error || row.worker_current_action || "-"}
                        </span>
                      ),
                    },
                  ]}
                />
                <Alert
                  style={{ marginTop: 16 }}
                  type={workerSessionApiUnavailable ? "warning" : "info"}
                  showIcon
                  message={
                    workerSessionApiUnavailable
                      ? "Worker session monitor belum tersedia atau worker sedang tidak bisa dijangkau."
                      : "Panel ini menunjukkan runtime state worker. Backlog utama pipeline tetap berada di backend queue sebelum target dipilih ke worker yang idle."
                  }
                />
              </Card>

              <Card
                className="panel-card"
                title={
                  <Flex justify="space-between" align="center" gap={12}>
                    <span>Pipeline Status</span>
                    <Tooltip title="Edit Schedule">
                      <Button
                        shape="circle"
                        icon={<SettingOutlined />}
                        aria-label="Edit Schedule"
                        onClick={() => setIsScheduleModalOpen(true)}
                      />
                    </Tooltip>
                  </Flex>
                }
              >
                <Descriptions size="small" column={1} bordered>
                  <Descriptions.Item label="Mode">
                    {renderStatusTag(formatPipelineMode(effectivePipelineMode))}
                  </Descriptions.Item>
                  <Descriptions.Item label="Started at">
                    {formatDate(pipelineStatus?.started_at || null)}
                  </Descriptions.Item>
                  <Descriptions.Item label="Last scheduled run">
                    {formatDate(pipelineStatus?.last_scheduled_run_at || null)}
                  </Descriptions.Item>
                  <Descriptions.Item label="Next scheduled run">
                    {formatDate(pipelineStatus?.next_scheduled_run_at || null)}
                  </Descriptions.Item>
                  <Descriptions.Item label="Schedule mode">
                    {pipelineStatus?.schedule_mode === "fixed_time" ? "Fixed Time" : "Interval"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Interval hours">
                    {pipelineStatus?.schedule_interval_hours || 6}
                  </Descriptions.Item>
                  <Descriptions.Item label="Schedule">
                    {pipelineStatus?.interval_label || "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Timezone">
                    {pipelineStatus?.schedule_timezone || "-"}
                  </Descriptions.Item>
                </Descriptions>
                <Alert
                  style={{ marginTop: 16 }}
                  type={pipelineApiUnavailable ? "warning" : "info"}
                  showIcon
                  message={
                    pipelineStatus?.message ||
                    statusMessage ||
                    (pipelineApiUnavailable
                      ? "Endpoint pipeline status belum tersedia. Panel ini masih fallback ke data /jobs."
                      : "Belum ada status scheduler yang dikirim backend.")
                  }
                />
              </Card>

              <Card className="panel-card" title="Latest Execution">
                {selectedExecution ? (
                  <>
                    <Descriptions size="small" column={1} bordered>
                    <Descriptions.Item label="job_id">{selectedExecution.job_id}</Descriptions.Item>
                      <Descriptions.Item label="assigned_worker">
                        {selectedExecution.assigned_worker || "-"}
                      </Descriptions.Item>
                      <Descriptions.Item label="execution_type">{selectedExecution.execution_type}</Descriptions.Item>
                      <Descriptions.Item label="job_type">{selectedExecution.job_type}</Descriptions.Item>
                      <Descriptions.Item label="target_account">
                        {selectedExecution.target_account || "-"}
                      </Descriptions.Item>
                      <Descriptions.Item label="status">
                        {renderStatusTag(selectedExecution.status)}
                      </Descriptions.Item>
                      <Descriptions.Item label="started_at">
                        {formatDate(selectedExecution.started_at)}
                      </Descriptions.Item>
                      <Descriptions.Item label="finished_at">
                        {formatDate(selectedExecution.finished_at)}
                      </Descriptions.Item>
                      <Descriptions.Item label="duration">
                        {selectedExecution.duration ||
                          formatDurationFromDates(selectedExecution.started_at, selectedExecution.finished_at)}
                      </Descriptions.Item>
                    </Descriptions>
                    <Alert
                      style={{ marginTop: 16 }}
                      type="info"
                      showIcon
                      message="Detail ini berasal dari social_pipeline_executions berdasarkan job_id yang dipilih."
                    />
                    <Alert
                      style={{ marginTop: 12 }}
                      type={selectedExecution.error_message ? "error" : "success"}
                      showIcon
                      message={selectedExecution.error_message || "Tidak ada error message."}
                    />
                  </>
                ) : (
                  <Text type="secondary">Belum ada eksekusi yang tercatat.</Text>
                )}
              </Card>
            </Flex>
          </Col>
        </Row>
      </section>

      <section className="page-section">
        <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
          <div>
            <Text className="eyebrow-text">Jobs</Text>
            <Title level={3} className="section-title">
              Recent pipeline executions
            </Title>
          </div>
          <Paragraph className="section-copy">
            Ringkasan siklus menggabungkan semua target dan global jobs, sedangkan history tetap menampilkan row per execution.
          </Paragraph>
        </Flex>

        <Flex vertical gap={18}>
          <Card
            className="panel-card"
            extra={isExecutionHistoryAutoRefreshing ? <Tag color="success">Auto refresh active</Tag> : null}
            title="Cycle summary"
          >
            <Table<PipelineCycleSummary>
              rowKey="cycle_id"
              columns={cycleColumns}
              dataSource={recentCycleSummaries}
              locale={{ emptyText: "Belum ada cycle yang tercatat." }}
              pagination={{ pageSize: 5, showSizeChanger: false }}
              scroll={{ x: 1100 }}
            />
          </Card>

          <Card
            className="panel-card"
            title="Execution history"
          >
            <Table<RecentJobRow>
              rowKey="job_id"
              columns={jobColumns}
              dataSource={recentJobRows}
              locale={{ emptyText: "No jobs yet." }}
              pagination={{ pageSize: 10, showSizeChanger: false }}
              scroll={{ x: 1200 }}
              rowClassName={(job) => (job.job_id === selectedJobId ? "ant-table-row-selected" : "")}
            />
          </Card>
        </Flex>
      </section>

      <Modal
        open={isScheduleModalOpen}
        title="Auto Pipeline Schedule"
        okText="Save Schedule"
        confirmLoading={isUpdatingSchedule}
        onOk={() => void handleScheduleSubmit()}
        onCancel={() => setIsScheduleModalOpen(false)}
      >
        <Form layout="vertical">
          <Form.Item label="Schedule mode">
            <Select
              value={scheduleMode}
              options={[
                { value: "interval", label: "Interval" },
                { value: "fixed_time", label: "Fixed Time" },
              ]}
              onChange={(value) => {
                setScheduleMode(value as PipelineScheduleMode);
                setScheduleFormError(null);
              }}
            />
          </Form.Item>
          <Form.Item label="Interval hours">
            <Input
              value={scheduleIntervalHours}
              inputMode="numeric"
              disabled={scheduleMode !== "interval"}
              onChange={(event) => {
                setScheduleIntervalHours(event.target.value);
                setScheduleFormError(null);
              }}
            />
          </Form.Item>
          <Form.Item label="Execution times" style={{ marginBottom: 8 }}>
            <Select
              mode="tags"
              value={scheduleFixedTimes}
              tokenSeparators={[","]}
              placeholder="09:00, 12:00, 15:00, 18:00"
              disabled={scheduleMode !== "fixed_time"}
              options={(pipelineStatus?.schedule_fixed_times || []).map((value) => ({
                value,
                label: value,
              }))}
              onChange={(values) => {
                setScheduleFixedTimes(normalizeScheduleTimes(values));
                setScheduleFormError(null);
              }}
            />
          </Form.Item>
          <Descriptions size="small" column={1} bordered>
            <Descriptions.Item label="Timezone">
              {pipelineStatus?.schedule_timezone || "Asia/Jakarta"}
            </Descriptions.Item>
            <Descriptions.Item label="Current schedule">
              {pipelineStatus?.interval_label || "-"}
            </Descriptions.Item>
          </Descriptions>
          {scheduleFormError ? (
            <Alert
              style={{ marginTop: 12 }}
              type="error"
              showIcon
              message={scheduleFormError}
            />
          ) : null}
        </Form>
      </Modal>

      <Modal
        open={isDetailModalOpen}
        title="social_extraction_jobs detail"
        width={1000}
        footer={
          <Space>
            <Button
              icon={<ReloadOutlined />}
              disabled={!selectedExecution?.job_id}
              onClick={() => {
                if (!selectedExecution?.job_id) {
                  return;
                }
                void onRefreshExecutionDetail(
                  selectedExecution.job_id,
                  selectedExecutionJobs?.page || 1,
                );
              }}
            >
              Refresh Data
            </Button>
            <Button onClick={() => setIsDetailModalOpen(false)}>
              Close
            </Button>
          </Space>
        }
        onCancel={() => setIsDetailModalOpen(false)}
      >
        {selectedExecution ? (
          <Descriptions size="small" column={1} bordered style={{ marginBottom: 16 }}>
            <Descriptions.Item label="job_id">{selectedExecution.job_id}</Descriptions.Item>
            <Descriptions.Item label="target_account">
              {selectedExecution.target_account || "-"}
            </Descriptions.Item>
            <Descriptions.Item label="status">
              {renderStatusTag(selectedExecution.status)}
            </Descriptions.Item>
          </Descriptions>
        ) : null}

        {selectedExecutionJobs === null ? (
          <Text type="secondary">Memuat detail social_extraction_jobs...</Text>
        ) : selectedExecutionJobs.items.length ? (
          <>
            <Alert
              style={{ marginBottom: 16 }}
              type="info"
              showIcon
              message="Menampilkan detail langsung dari tabel social_extraction_jobs, 10 data per halaman."
            />
            <Table<ExtractionJobDetail>
              rowKey="job_id"
              columns={extractionJobColumns}
              dataSource={selectedExecutionJobs.items}
              pagination={{
                current: selectedExecutionJobs.page,
                pageSize: selectedExecutionJobs.page_size,
                total: selectedExecutionJobs.total_items,
                onChange: onSelectedExecutionJobsPageChange,
                showSizeChanger: false,
              }}
              scroll={{ x: 760 }}
            />
          </>
        ) : (
          <Alert
            type="warning"
            showIcon
            message="Belum ada detail social_extraction_jobs untuk pipeline job ini. Untuk data lama, relasi ini memang belum tersimpan."
          />
        )}
      </Modal>
    </>
  );
}
