import { useEffect, useMemo, useState } from "react";
import {
  BranchesOutlined,
  CheckCircleOutlined,
  ClusterOutlined,
  CloseCircleOutlined,
  DeleteOutlined,
  NodeIndexOutlined,
  EyeOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { Alert, Button, Card, Checkbox, Col, Collapse, Descriptions, Drawer, Flex, Form, Input, InputNumber, Modal, Row, Space, Table, Tabs, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import ReactECharts from "echarts-for-react";

import {
  deleteSocialIssue,
  generatePreviewClusterIssues,
  getPendingClusterPreviewDetail,
  getPendingClusterPreview,
  getSocialIssueDetail,
  getIssueDetectionJobs,
  getIssueDetectionStatus,
  getIssueMergeHistory,
  listSocialIssues,
  runIssueMergeBackfill,
  runIssueDetectionStep,
  type IssueMergeHistoryItem,
  type IssueMergeBackfillResult,
  type PendingClusterPreviewDetail,
  type PendingClusterPreview,
  type PendingClusterPreviewItem,
  type IssueDetectionJob,
  type IssueDetectionRunResponse,
  type IssueDetectionStatus,
  type IssueDetectionStep,
  type PlatformName,
  type RejectedClusterSummary,
  type SocialIssueClusterPoint,
  type SocialIssueDetail,
  type SocialIssueListItem,
  type SocialPlatform,
} from "../../../lib/api";
import { formatDate, formatDateOnly, formatDurationFromDates, platformLabel } from "../../../lib/app-helpers";

const { Paragraph, Text, Title } = Typography;

export type IssueDetectionPageProps = {
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
};

type StepConfig = {
  step: IssueDetectionStep;
  label: string;
  description: string;
};

const STEP_CONFIGS: StepConfig[] = [
  {
    step: "run_cluster_preview_pipeline",
    label: "Run Until Cluster Preview",
    description: "Jalankan embedding, assign existing, lalu berhenti setelah clustering untuk review cluster.",
  },
  {
    step: "generate_pending_embeddings",
    label: "Generate Embeddings",
    description: "Ambil content enriched yang pending, generate embedding CPU batch 8.",
  },
  {
    step: "assign_existing_issues",
    label: "Assign Existing",
    description: "Cocokkan content ke centroid issue aktif/cooling down.",
  },
  {
    step: "cluster_pending_contents",
    label: "Cluster Pending",
    description: "Cluster content pending per primary topic dengan DBSCAN cosine.",
  },
  {
    step: "update_issue_lifecycle",
    label: "Update Lifecycle",
    description: "Pindahkan status issue berdasarkan last seen window.",
  },
];

function stepLabel(step: IssueDetectionStep) {
  if (step === "run_issue_detection_pipeline") {
    return "Run Full Issue Detection";
  }
  if (step === "merge_issue_backfill") {
    return "Merge Issue Backfill";
  }
  if (step === "issue_metrics_refresh") {
    return "Refresh Issue Metrics";
  }
  if (step === "generate_cluster_preview_issues") {
    return "Generate Preview Cluster Issues";
  }
  return STEP_CONFIGS.find((item) => item.step === step)?.label || step;
}

function assignmentColor(status: string) {
  if (status === "ASSIGNED") {
    return "#22c55e";
  }
  if (status === "LOW_CONFIDENCE") {
    return "#f59e0b";
  }
  if (status === "PENDING") {
    return "#64748b";
  }
  return "#ef4444";
}

function consistencyColor(status: string | null | undefined) {
  if (status === "CONSISTENT") {
    return "success";
  }
  if (status === "PARTIAL") {
    return "warning";
  }
  if (status === "INCONSISTENT") {
    return "error";
  }
  return "default";
}

function growthLevelColor(level: string | null | undefined) {
  if (level === "RAPID") {
    return "error";
  }
  if (level === "RISING") {
    return "success";
  }
  if (level === "DECLINING") {
    return "default";
  }
  return "processing";
}

function clusterStatusColor(status: string) {
  if (status === "GENERATED") {
    return "success";
  }
  if (status === "REJECTED" || status === "FAILED") {
    return "error";
  }
  if (status === "PREVIEW") {
    return "processing";
  }
  return "default";
}

function mergeDecisionColor(decision: string) {
  if (decision === "AUTO_MERGE") {
    return "success";
  }
  if (decision === "DO_NOT_MERGE") {
    return "warning";
  }
  if (decision === "MERGE_CANDIDATE") {
    return "processing";
  }
  return "default";
}

function formatMetric(value: number | null | undefined, digits = 4) {
  return value == null ? "-" : value.toFixed(digits);
}

function formatTooltipCaption(value: string | null | undefined) {
  const text = (value || "-").trim();
  if (text === "-") {
    return text;
  }
  const compact = text.replace(/\s+/g, " ");
  if (compact.length <= 220) {
    return compact;
  }
  return `${compact.slice(0, 220)}...`;
}

function rejectedClustersFromJob(job: IssueDetectionJob): RejectedClusterSummary[] {
  const raw = job.result?.rejected_clusters;
  if (!Array.isArray(raw)) {
    return [];
  }
  return raw
    .filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null)
    .map((item) => ({
      cluster_id: String(item.cluster_id || ""),
      members: Number(item.members || 0),
      reason: typeof item.reason === "string" ? item.reason : null,
    }))
    .filter((item) => item.cluster_id);
}

function mergeBackfillResultFromJob(job: IssueDetectionJob | null | undefined): IssueMergeBackfillResult | null {
  const result = job?.result;
  if (!result) {
    return null;
  }
  return {
    processed_issues: Number(result.processed_issues || 0),
    candidate_pairs: Number(result.candidate_pairs || 0),
    auto_merged: Number(result.auto_merged || 0),
    do_not_merge: Number(result.do_not_merge || 0),
    failed: Number(result.failed || 0),
  };
}

function formatClusterBadge(index: number) {
  return `Cluster ${String(index + 1).padStart(2, "0")}`;
}

export default function IssueDetectionPage({
  activePlatform,
  platforms,
}: IssueDetectionPageProps) {
  const [activeTab, setActiveTab] = useState("pipeline");
  const [batchSize, setBatchSize] = useState(100);
  const [previewLimit, setPreviewLimit] = useState(40);
  const [forceReprocess, setForceReprocess] = useState(false);
  const [backfillMode, setBackfillMode] = useState(false);
  const [runningStep, setRunningStep] = useState<IssueDetectionStep | null>(null);
  const [lastResponse, setLastResponse] = useState<IssueDetectionRunResponse | null>(null);
  const [trackedTaskId, setTrackedTaskId] = useState<string | null>(null);
  const [status, setStatus] = useState<IssueDetectionStatus | null>(null);
  const [jobs, setJobs] = useState<IssueDetectionJob[]>([]);
  const [mergeHistory, setMergeHistory] = useState<IssueMergeHistoryItem[]>([]);
  const [issues, setIssues] = useState<SocialIssueListItem[]>([]);
  const [issueSearch, setIssueSearch] = useState("");
  const [appliedIssueSearch, setAppliedIssueSearch] = useState("");
  const [issuesLoading, setIssuesLoading] = useState(false);
  const [mergeHistoryLoading, setMergeHistoryLoading] = useState(false);
  const [clusterPreview, setClusterPreview] = useState<PendingClusterPreview | null>(null);
  const [clusterPreviewLoading, setClusterPreviewLoading] = useState(false);
  const [selectedPreviewClusterIds, setSelectedPreviewClusterIds] = useState<string[]>([]);
  const [selectedPreviewCluster, setSelectedPreviewCluster] = useState<PendingClusterPreviewDetail | null>(null);
  const [previewClusterDetailLoading, setPreviewClusterDetailLoading] = useState(false);
  const [selectedIssue, setSelectedIssue] = useState<SocialIssueDetail | null>(null);
  const [issueDetailLoading, setIssueDetailLoading] = useState(false);
  const [statusLoading, setStatusLoading] = useState(false);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const previewClusterMeta = useMemo(() => {
    const items = clusterPreview?.items ?? [];
    const colorPalette = [
      "#5b8ff9",
      "#61dDAA",
      "#65789b",
      "#f6bd16",
      "#7262fd",
      "#78d3f8",
      "#9661bc",
      "#f6903d",
      "#008685",
      "#f08bb4",
      "#c2c8d5",
      "#6dc8ec",
    ];
    return new Map(
      items.map((item, index) => [
        item.cluster_id,
        {
          shortLabel: formatClusterBadge(index),
          color: colorPalette[index % colorPalette.length],
          index,
        },
      ]),
    );
  }, [clusterPreview]);

  const selectedPlatformLabel = useMemo(
    () => platformLabel(activePlatform, platforms),
    [activePlatform, platforms],
  );
  const latestMergeBackfillJob = useMemo(
    () => jobs.find((job) => job.step === "merge_issue_backfill" && job.status === "SUCCEEDED" && job.result) ?? null,
    [jobs],
  );
  const latestMergeBackfillResult = useMemo(
    () => mergeBackfillResultFromJob(latestMergeBackfillJob),
    [latestMergeBackfillJob],
  );
  const mergeBackfillRunning = Boolean(
    runningStep === "merge_issue_backfill" ||
      (trackedTaskId && lastResponse?.step === "merge_issue_backfill") ||
      jobs.some((job) => job.step === "merge_issue_backfill" && (job.status === "RUNNING" || job.status === "RETRYING")),
  );
  const latestIssueMetricsJob = useMemo(
    () => jobs.find((job) => job.step === "issue_metrics_refresh") ?? null,
    [jobs],
  );
  const issueMetricsRunning = Boolean(
    runningStep === "issue_metrics_refresh" ||
      (trackedTaskId && lastResponse?.step === "issue_metrics_refresh") ||
      jobs.some((job) => job.step === "issue_metrics_refresh" && (job.status === "RUNNING" || job.status === "RETRYING")),
  );

  const jobColumns = useMemo<ColumnsType<IssueDetectionJob>>(
    () => [
      {
        title: "Status",
        dataIndex: "status",
        render: (status: IssueDetectionJob["status"]) => (
          <Tag color={status === "SUCCEEDED" ? "success" : status === "FAILED" ? "error" : "processing"}>
            {status}
          </Tag>
        ),
      },
      {
        title: "Step",
        dataIndex: "step",
        render: (step: string) => stepLabel(step as IssueDetectionStep),
      },
      {
        title: "Retry",
        dataIndex: "retry_count",
        width: 80,
      },
      {
        title: "Tokens",
        render: (_value: unknown, job: IssueDetectionJob) =>
          `${job.input_token_count ?? 0} / ${job.output_token_count ?? 0}`,
      },
      {
        title: "Rejected",
        render: (_value: unknown, job: IssueDetectionJob) => {
          const rejected = rejectedClustersFromJob(job);
          if (!rejected.length) {
            return "-";
          }
          const first = rejected[0];
          return (
            <Space direction="vertical" size={2}>
              <Tag color="warning">{rejected.length} cluster</Tag>
              <Text type="secondary" title={first.reason || undefined} style={{ maxWidth: 320 }} ellipsis>
                {first.reason || first.cluster_id}
              </Text>
            </Space>
          );
        },
      },
      {
        title: "Error",
        dataIndex: "error",
        ellipsis: true,
        render: (value?: string | null) => value || "-",
      },
      {
        title: "Started",
        dataIndex: "started_at",
        render: (value: string) => new Date(value).toLocaleString(),
      },
    ],
    [],
  );

  const mergeHistoryColumns = useMemo<ColumnsType<IssueMergeHistoryItem>>(
    () => [
      {
        title: "Decision",
        dataIndex: "decision",
        width: 150,
        render: (value: string) => <Tag color={mergeDecisionColor(value)}>{value}</Tag>,
      },
      {
        title: "Survivor",
        key: "survivor",
        render: (_value, item) => (
          <Flex vertical gap={2}>
            <Text strong>#{item.survivor_issue_id}</Text>
            <Text style={{ maxWidth: 320 }} ellipsis>
              {item.survivor_issue_name}
            </Text>
            <Tag>{item.survivor_issue_status}</Tag>
          </Flex>
        ),
      },
      {
        title: "Source",
        key: "source",
        render: (_value, item) => (
          <Flex vertical gap={2}>
            <Text strong>#{item.source_issue_id}</Text>
            <Text style={{ maxWidth: 320 }} ellipsis>
              {item.source_issue_name}
            </Text>
            <Tag>{item.source_issue_status}</Tag>
          </Flex>
        ),
      },
      {
        title: "Score",
        dataIndex: "merge_score",
        width: 100,
        render: (value: number | null) => formatMetric(value, 4),
      },
      {
        title: "Anchors",
        dataIndex: "shared_case_anchors",
        width: 220,
        render: (value: string[]) =>
          value.length ? (
            <Space size={[4, 4]} wrap>
              {value.slice(0, 4).map((item) => (
                <Tag key={item}>{item}</Tag>
              ))}
              {value.length > 4 ? <Tag>+{value.length - 4}</Tag> : null}
            </Space>
          ) : (
            "-"
          ),
      },
      {
        title: "Reason",
        dataIndex: "reason",
        ellipsis: true,
        render: (value: string | null) => value || "-",
      },
      {
        title: "Created",
        dataIndex: "created_at",
        width: 180,
        render: (value: string) => new Date(value).toLocaleString(),
      },
    ],
    [],
  );

  const issueColumns = useMemo<ColumnsType<SocialIssueListItem>>(
    () => [
      {
        title: "Issue",
        key: "issue_name",
        render: (_value, issue) => (
          <Flex vertical gap={2}>
            <Text strong>{issue.issue_name}</Text>
            {issue.canonical_event_summary ? (
              <Text type="secondary" style={{ fontSize: 12 }}>
                {issue.canonical_event_summary}
              </Text>
            ) : null}
            <Space size={4} wrap>
              <Tag color="purple">{issue.issue_scope}</Tag>
              <Tag color="blue">{issue.primary_topic}</Tag>
              {issue.subtopic ? <Tag>{issue.subtopic}</Tag> : null}
              {issue.location ? <Tag color="geekblue">{issue.location}</Tag> : null}
            </Space>
          </Flex>
        ),
      },
      {
        title: "Status",
        dataIndex: "status",
        width: 140,
        render: (value: SocialIssueListItem["status"]) => <Tag color={value === "ACTIVE" ? "success" : "default"}>{value}</Tag>,
      },
      {
        title: "Contents",
        dataIndex: "content_count",
        width: 100,
      },
      {
        title: "Growth",
        key: "growth",
        width: 180,
        render: (_value, issue) => (
          <Flex vertical gap={2}>
            <Space size={4} wrap>
              <Tag color={growthLevelColor(issue.growth_level)}>{issue.growth_level}</Tag>
              <Text>{formatMetric(issue.growth_rate, 2)}x</Text>
            </Space>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {issue.current_window_count} now / {issue.previous_window_count} prev · {issue.absolute_growth >= 0 ? "+" : ""}
              {issue.absolute_growth}
            </Text>
          </Flex>
        ),
      },
      {
        title: "Priority",
        dataIndex: "priority_score",
        width: 110,
        render: (value: number) => formatMetric(value, 3),
        sorter: (a, b) => a.priority_score - b.priority_score,
      },
      {
        title: "Metrics At",
        dataIndex: "metrics_calculated_at",
        width: 170,
        render: (value: string | null) => (value ? formatDate(value) : "-"),
      },
      {
        title: "First Seen",
        dataIndex: "first_seen_at",
        width: 180,
        render: (value: string) => new Date(value).toLocaleString(),
      },
      {
        title: "Last Seen",
        dataIndex: "last_seen_at",
        width: 180,
        render: (value: string) => new Date(value).toLocaleString(),
      },
      {
        title: "",
        key: "action",
        width: 112,
        render: (_value, issue) => (
          <Space size={4}>
            <Button
              type="text"
              icon={<EyeOutlined />}
              aria-label="Lihat detail issue"
              onClick={() => void openIssue(issue.id)}
            />
            <Button
              danger
              type="text"
              icon={<DeleteOutlined />}
              aria-label="Hapus issue"
              onClick={() => void handleDeleteIssue(issue)}
            />
          </Space>
        ),
      },
    ],
    [activePlatform, selectedIssue],
  );

  const previewClusterColumns = useMemo<ColumnsType<PendingClusterPreviewItem>>(
    () => [
      {
        title: "Cluster",
        key: "cluster",
        render: (_value, item) => (
          <Flex vertical gap={2}>
            <Text strong>{previewClusterMeta.get(item.cluster_id)?.shortLabel || item.cluster_id}</Text>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {item.cluster_id}
            </Text>
            <Space size={4} wrap>
              <Tag color="blue">{item.primary_topic}</Tag>
              {item.subtopic ? <Tag>{item.subtopic}</Tag> : null}
              <Tag color={item.status === "PREVIEW" ? "processing" : item.status === "GENERATED" ? "success" : "default"}>
                {item.status}
              </Tag>
            </Space>
          </Flex>
        ),
      },
      { title: "Members", dataIndex: "member_count", width: 90 },
      {
        title: "Mean",
        dataIndex: "mean_similarity",
        width: 90,
        render: (value: number | null) => formatMetric(value, 3),
      },
      {
        title: "P10",
        dataIndex: "p10_similarity",
        width: 90,
        render: (value: number | null) => formatMetric(value, 3),
      },
      {
        title: "Prob.",
        dataIndex: "mean_cluster_probability",
        width: 90,
        render: (value: number | null) => formatMetric(value, 3),
      },
      {
        title: "Representatives",
        dataIndex: "representative_captions",
        render: (value: string[]) => (
          <Flex vertical gap={4}>
            {value.slice(0, 3).map((caption, index) => (
              <Text key={`${index}-${caption.slice(0, 16)}`} style={{ fontSize: 12 }}>
                {caption}
              </Text>
            ))}
          </Flex>
        ),
      },
      {
        title: "",
        key: "action",
        width: 72,
        render: (_value, item) => (
          <Button
            type="text"
            icon={<EyeOutlined />}
            aria-label="Lihat detail cluster"
            onClick={() => void openPreviewCluster(item.cluster_id)}
          />
        ),
      },
    ],
    [previewClusterMeta],
  );

  const previewClusterMemberColumns = useMemo<ColumnsType<NonNullable<PendingClusterPreviewDetail>["members"][number]>>(
    () => [
      {
        title: "Author",
        dataIndex: "author_username",
        width: 160,
        render: (value: string | null) => value || "-",
      },
      {
        title: "Caption",
        dataIndex: "caption",
        width: 520,
        render: (value: string | null) => <span className="table-cell-wrap">{value || "-"}</span>,
      },
      {
        title: "Published",
        dataIndex: "published_at",
        width: 180,
        render: (value: string | null) => (value ? new Date(value).toLocaleString() : "-"),
      },
      {
        title: "Metadata",
        key: "metadata",
        width: 240,
        render: (_value, item) => (
          <Flex vertical gap={2}>
            <Text>{item.main_entity || "-"}</Text>
            <Text type="secondary">{item.main_event || "-"}</Text>
            <Text type="secondary">{item.location || "-"}</Text>
            <Text type="secondary">{formatDateOnly(item.event_date)}</Text>
          </Flex>
        ),
      },
      {
        title: "Status",
        dataIndex: "issue_assignment_status",
        width: 140,
        render: (value: string | null) => value || "PENDING",
      },
      {
        title: "Prob.",
        dataIndex: "cluster_probability",
        width: 90,
        render: (value: number | null) => formatMetric(value, 3),
      },
      {
        title: "Outlier",
        dataIndex: "cluster_outlier_score",
        width: 90,
        render: (value: number | null) => formatMetric(value, 3),
      },
      {
        title: "Subtopic",
        dataIndex: "subtopic",
        width: 160,
        render: (value: string | null) => value || "-",
      },
    ],
    [],
  );

  const issueContentColumns = useMemo<ColumnsType<NonNullable<SocialIssueDetail>["contents"][number]>>(
    () => [
      {
        title: "Author",
        dataIndex: "author_username",
        width: 160,
        render: (value: string | null) => value || "-",
      },
      {
        title: "Caption",
        dataIndex: "caption",
        width: 320,
        render: (value: string | null) => <span className="table-cell-wrap">{value || "-"}</span>,
      },
      {
        title: "Published",
        dataIndex: "published_at",
        width: 180,
        render: (value: string | null) => (value ? new Date(value).toLocaleString() : "-"),
      },
      {
        title: "Assigned",
        dataIndex: "assigned_at",
        width: 180,
        render: (value: string | null) => (value ? new Date(value).toLocaleString() : "-"),
      },
      {
        title: "Metadata",
        key: "metadata",
        width: 240,
        render: (_value, item) => (
          <Flex vertical gap={2}>
            <Text>{item.main_entity || "-"}</Text>
            <Text type="secondary">{item.main_event || "-"}</Text>
            <Text type="secondary">{item.location || "-"}</Text>
            <Text type="secondary">{formatDateOnly(item.event_date)}</Text>
          </Flex>
        ),
      },
      {
        title: "Similarity",
        dataIndex: "similarity",
        width: 110,
        render: (value: number | null) => (value === null ? "-" : value.toFixed(4)),
      },
      {
        title: "Source",
        dataIndex: "similarity_source",
        width: 220,
        render: (value: string | null) => value || "-",
      },
      {
        title: "Consistency",
        dataIndex: "event_consistency_status",
        width: 140,
        render: (value: string | null) => <Tag color={consistencyColor(value)}>{value || "UNKNOWN"}</Tag>,
      },
      {
        title: "Prob.",
        dataIndex: "cluster_probability",
        width: 90,
        render: (value: number | null) => (value === null ? "-" : value.toFixed(3)),
      },
      {
        title: "Outlier",
        dataIndex: "cluster_outlier_score",
        width: 90,
        render: (value: number | null) => (value === null ? "-" : value.toFixed(3)),
      },
      {
        title: "Link",
        dataIndex: "content_url",
        width: 100,
        render: (value: string) => (
          <Button type="link" href={value} target="_blank" rel="noreferrer">
            Open
          </Button>
        ),
      },
      {
        title: "Reasons",
        dataIndex: "event_consistency_reasons",
        width: 220,
        render: (value: string[] | null | undefined) =>
          value && value.length ? (
            <Space size={[4, 4]} wrap>
              {value.map((item) => (
                <Tag key={item}>{item}</Tag>
              ))}
            </Space>
          ) : (
            "-"
          ),
      },
    ],
    [],
  );

  const clusterChartOption = useMemo(() => {
    const clusterView = selectedIssue?.cluster_view;
    if (!clusterView) {
      return null;
    }
    const groups = ["ASSIGNED", "LOW_CONFIDENCE", "PENDING", "FAILED"].map((status) => ({
      name: status,
      type: "scatter",
      symbolSize: 14,
      itemStyle: { color: assignmentColor(status) },
      data: clusterView.points
        .filter((point) => point.issue_assignment_status === status)
        .map((point: SocialIssueClusterPoint) => ({
          value: [point.x, point.y],
          contentId: point.content_id,
          author: point.author_username,
          similarity: point.similarity,
          similaritySource: point.similarity_source,
          eventConsistencyStatus: point.event_consistency_status,
          probability: point.cluster_probability,
          outlier: point.cluster_outlier_score,
          caption: point.caption,
        })),
    }));

    return {
      animation: false,
      tooltip: {
        trigger: "item",
        formatter: (params: {
          seriesName: string;
          data?: {
            contentId: number;
            author?: string | null;
            similarity?: number | null;
            similaritySource?: string | null;
            eventConsistencyStatus?: string | null;
            probability?: number | null;
            outlier?: number | null;
            caption?: string | null;
          };
        }) => {
          const data = params.data;
          if (!data) {
            return params.seriesName;
          }
          const caption = formatTooltipCaption(data.caption);
          return [
            '<div style="max-width: 360px; white-space: normal; line-height: 1.45;">',
            `<div style="font-weight: 600; margin-bottom: 6px;">${params.seriesName}</div>`,
            `<div><strong>Content ID:</strong> ${data.contentId}</div>`,
            `<div><strong>Author:</strong> ${data.author || "-"}</div>`,
            `<div><strong>Similarity:</strong> ${data.similarity == null ? "-" : data.similarity.toFixed(4)}</div>`,
            `<div><strong>Source:</strong> ${data.similaritySource || "-"}</div>`,
            `<div><strong>Consistency:</strong> ${data.eventConsistencyStatus || "UNKNOWN"}</div>`,
            `<div><strong>Probability:</strong> ${data.probability == null ? "-" : data.probability.toFixed(3)}</div>`,
            `<div><strong>Outlier:</strong> ${data.outlier == null ? "-" : data.outlier.toFixed(3)}</div>`,
            `<div style="margin-top: 8px;"><strong>Caption</strong></div>`,
            `<div style="margin-top: 4px; color: #475569;">${caption}</div>`,
            "</div>",
          ].join("");
        },
      },
      legend: {
        top: 0,
      },
      grid: {
        left: 48,
        right: 24,
        top: 48,
        bottom: 40,
      },
      xAxis: {
        name: "PC1",
        scale: true,
      },
      yAxis: {
        name: "PC2",
        scale: true,
      },
      series: [
        ...groups,
        {
          name: "Issue Centroid",
          type: "scatter",
          symbol: "diamond",
          symbolSize: 18,
          itemStyle: { color: "#2563eb" },
          data: [{ value: [clusterView.centroid_x, clusterView.centroid_y] }],
        },
      ],
    };
  }, [selectedIssue]);

  const previewChartOption = useMemo(() => {
    const overallView = clusterPreview?.overall_view;
    if (!overallView) {
      return null;
    }
    return {
      animation: false,
      tooltip: {
        trigger: "item",
        formatter: (params: {
          data?: {
            clusterId: string;
            clusterLabel: string;
            contentId: number;
            caption?: string | null;
            topic?: string | null;
            subtopic?: string | null;
          };
        }) => {
          const data = params.data;
          if (!data) {
            return "Cluster point";
          }
          return [
            '<div style="max-width: 360px; white-space: normal; line-height: 1.45;">',
            `<div style="font-weight: 600; margin-bottom: 6px;">${data.clusterLabel}</div>`,
            `<div><strong>Cluster ID:</strong> ${data.clusterId}</div>`,
            `<div><strong>Content ID:</strong> ${data.contentId}</div>`,
            `<div><strong>Topic:</strong> ${data.topic || "-"}</div>`,
            `<div><strong>Subtopic:</strong> ${data.subtopic || "-"}</div>`,
            `<div style="margin-top: 8px;"><strong>Caption</strong></div>`,
            `<div style="margin-top: 4px; color: #475569;">${formatTooltipCaption(data.caption)}</div>`,
            "</div>",
          ].join("");
        },
      },
      legend: { show: false },
      grid: { left: 48, right: 24, top: 48, bottom: 40 },
      xAxis: { name: "PC1", scale: true },
      yAxis: { name: "PC2", scale: true },
      series: [
        {
          name: "Pending clusters",
          type: "scatter",
          symbolSize: 12,
          data: overallView.points.map((point) => {
            const clusterId = point.issue_assignment_status || "UNCLUSTERED";
            const meta = previewClusterMeta.get(clusterId);
            const item = clusterPreview?.items.find((entry) => entry.cluster_id === clusterId);
            return {
              value: [point.x, point.y],
              clusterId,
              clusterLabel: meta?.shortLabel || "Cluster",
              topic: item?.primary_topic || null,
              subtopic: item?.subtopic || null,
              contentId: point.content_id,
              caption: point.caption,
              itemStyle: {
                color: meta?.color || "#94a3b8",
              },
            };
          }),
        },
      ],
    };
  }, [clusterPreview, previewClusterMeta]);

  const previewClusterDetailChartOption = useMemo(() => {
    const clusterView = selectedPreviewCluster?.cluster_view;
    if (!clusterView) {
      return null;
    }
    const memberMap = new Map(selectedPreviewCluster.members.map((member) => [member.content_id, member]));
    return {
      animation: false,
      tooltip: {
        trigger: "item",
        formatter: (params: {
          seriesName: string;
          data?: {
            contentId?: number;
            caption?: string | null;
          };
        }) => {
          const data = params.data;
          if (!data?.contentId) {
            return params.seriesName;
          }
          return [
            '<div style="max-width: 360px; white-space: normal; line-height: 1.45;">',
            `<div style="font-weight: 600; margin-bottom: 6px;">${selectedPreviewCluster.cluster_id}</div>`,
            `<div><strong>Content ID:</strong> ${data.contentId}</div>`,
            `<div style="margin-top: 8px;"><strong>Caption</strong></div>`,
            `<div style="margin-top: 4px; color: #475569;">${formatTooltipCaption(data.caption)}</div>`,
            "</div>",
          ].join("");
        },
      },
      grid: { left: 48, right: 24, top: 24, bottom: 40 },
      xAxis: { name: "PC1", scale: true },
      yAxis: { name: "PC2", scale: true },
      series: [
        {
          name: selectedPreviewCluster?.cluster_id || "Cluster",
          type: "scatter",
          symbolSize: 14,
          data: clusterView.points.map((point) => {
            return {
              value: [point.x, point.y],
              contentId: point.content_id,
              caption: memberMap.get(point.content_id)?.caption || point.caption,
            };
          }),
        },
        {
          name: "Cluster Centroid",
          type: "scatter",
          symbol: "diamond",
          symbolSize: 18,
          itemStyle: { color: "#2563eb" },
          data: [{ value: [clusterView.centroid_x, clusterView.centroid_y] }],
        },
      ],
    };
  }, [selectedPreviewCluster]);

  const summary = status?.summary;

  async function handleRun(step: IssueDetectionStep) {
    setRunningStep(step);
    setError(null);
    setLastResponse(null);
    try {
      const response = await runIssueDetectionStep(step, {
        platform: activePlatform,
        batch_size: batchSize,
        force_reprocess: forceReprocess,
        backfill_mode: backfillMode,
      });
      setLastResponse(response);
      setTrackedTaskId(response.task_id);
      void refreshStatus();
      void refreshJobs();
      void refreshMergeHistory();
      void refreshIssues();
      void refreshClusterPreview();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Issue detection gagal dijalankan.");
    } finally {
      setRunningStep(null);
    }
  }

  function handleRunMergeBackfill() {
    Modal.confirm({
      title: "Run Merge Issue Backfill?",
      content:
        "Sistem akan mengecek ulang issue existing untuk mencari duplicate yang mungkin terlewat pada incremental merge.",
      okText: "Run Backfill",
      cancelText: "Cancel",
      onOk: async () => {
        const step: IssueDetectionStep = "merge_issue_backfill";
        setRunningStep(step);
        setError(null);
        setLastResponse(null);
        try {
          const response = await runIssueMergeBackfill({
            platform: activePlatform,
            batch_size: batchSize,
            force_reprocess: forceReprocess,
            backfill_mode: backfillMode,
          });
          setLastResponse(response);
          setTrackedTaskId(response.task_id);
          void refreshJobs();
          void refreshMergeHistory();
          void refreshIssues();
          void refreshStatus();
        } catch (exc) {
          setError(exc instanceof Error ? exc.message : "Merge issue backfill gagal dijalankan.");
        } finally {
          setRunningStep(null);
        }
      },
    });
  }

  async function refreshJobs() {
    setJobsLoading(true);
    try {
      const response = await getIssueDetectionJobs(activePlatform, 20);
      setJobs(response.items);
    } catch {
      // Keep the run controls usable even if job history is temporarily unavailable.
    } finally {
      setJobsLoading(false);
    }
  }

  async function refreshMergeHistory() {
    setMergeHistoryLoading(true);
    try {
      const response = await getIssueMergeHistory(activePlatform, 50);
      setMergeHistory(response.items);
    } catch {
      // Keep issue operations usable if merge history is temporarily unavailable.
    } finally {
      setMergeHistoryLoading(false);
    }
  }

  async function refreshIssues(search = appliedIssueSearch) {
    setIssuesLoading(true);
    try {
      const response = await listSocialIssues(activePlatform, 100, "recommended", true, search);
      setIssues(response.items);
    } catch {
      // Keep pipeline controls usable if issue list is unavailable.
    } finally {
      setIssuesLoading(false);
    }
  }

  function applyIssueSearch(value: string) {
    const normalized = value.trim();
    setIssueSearch(value);
    setAppliedIssueSearch(normalized);
    void refreshIssues(normalized);
  }

  async function refreshClusterPreview() {
    setClusterPreviewLoading(true);
    try {
      const response = await getPendingClusterPreview(activePlatform, previewLimit);
      setClusterPreview(response);
      setSelectedPreviewClusterIds((current) => {
        const available = new Set(response.items.map((item) => item.cluster_id));
        return current.filter((clusterId) => available.has(clusterId));
      });
    } catch {
      // Keep controls usable if preview is unavailable.
    } finally {
      setClusterPreviewLoading(false);
    }
  }

  async function openPreviewCluster(clusterId: string) {
    setPreviewClusterDetailLoading(true);
    setSelectedPreviewCluster(null);
    try {
      const response = await getPendingClusterPreviewDetail(clusterId, activePlatform);
      setSelectedPreviewCluster(response);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil detail cluster preview.");
    } finally {
      setPreviewClusterDetailLoading(false);
    }
  }

  async function handleGeneratePreviewClusters(clusterIds: string[] | null) {
    const step: IssueDetectionStep = "generate_cluster_preview_issues";
    setRunningStep(step);
    setError(null);
    setLastResponse(null);
    try {
      const response = await generatePreviewClusterIssues({
        platform: activePlatform,
        batch_size: batchSize,
        force_reprocess: forceReprocess,
        backfill_mode: backfillMode,
        cluster_run_id: clusterPreview?.cluster_run_id ?? null,
        cluster_ids: clusterIds,
      });
      setLastResponse(response);
      setTrackedTaskId(response.task_id);
      void refreshJobs();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Generate issue dari cluster preview gagal dijalankan.");
    } finally {
      setRunningStep(null);
    }
  }

  async function refreshStatus() {
    setStatusLoading(true);
    try {
      const response = await getIssueDetectionStatus(activePlatform);
      setStatus(response);
    } catch {
      // Keep controls available even if summary fetch fails.
    } finally {
      setStatusLoading(false);
    }
  }

  async function openIssue(issueId: number) {
    setIssueDetailLoading(true);
    setSelectedIssue(null);
    try {
      const response = await getSocialIssueDetail(issueId, activePlatform);
      setSelectedIssue(response);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil detail issue.");
    } finally {
      setIssueDetailLoading(false);
    }
  }

  async function handleDeleteIssue(issue: SocialIssueListItem) {
    const confirmed = window.confirm(
      `Hapus issue "${issue.issue_name}"? Content yang sudah assigned akan dikembalikan ke PENDING.`,
    );
    if (!confirmed) {
      return;
    }

    setIssuesLoading(true);
    setError(null);
    try {
      await deleteSocialIssue(issue.id, activePlatform);
      setIssues((current) => current.filter((item) => item.id !== issue.id));
      if (selectedIssue?.id === issue.id) {
        setSelectedIssue(null);
      }
      void refreshStatus();
      void refreshClusterPreview();
      void refreshMergeHistory();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal menghapus issue.");
    } finally {
      setIssuesLoading(false);
    }
  }

  useEffect(() => {
    void refreshStatus();
    void refreshJobs();
    void refreshMergeHistory();
    void refreshIssues();
    void refreshClusterPreview();
    setSelectedIssue(null);
  }, [activePlatform]);

  useEffect(() => {
    if (!trackedTaskId) {
      return undefined;
    }

    let cancelled = false;
    const interval = window.setInterval(async () => {
      try {
        const nextJobs = await getIssueDetectionJobs(activePlatform, 20);
        if (cancelled) {
          return;
        }
        setJobs(nextJobs.items);
        const trackedJob = nextJobs.items.find((item) => item.celery_task_id === trackedTaskId);
        if (!trackedJob) {
          return;
        }
        if (trackedJob.status === "RUNNING" || trackedJob.status === "RETRYING") {
          return;
        }
        window.clearInterval(interval);
        setTrackedTaskId(null);
        void refreshStatus();
        void refreshMergeHistory();
        void refreshIssues();
        void refreshClusterPreview();
        if (trackedJob.step === "run_cluster_preview_pipeline") {
          setActiveTab("cluster-preview");
        } else if (trackedJob.step === "run_issue_detection_pipeline") {
          setActiveTab("issues");
        } else if (trackedJob.step === "merge_issue_backfill") {
          setActiveTab("issues");
        } else if (trackedJob.step === "issue_metrics_refresh") {
          setActiveTab("issues");
        }
      } catch {
        // Keep polling lightweight and silent; manual refresh remains available.
      }
    }, 4000);

    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [trackedTaskId, activePlatform]);

  return (
    <div className="page-section">
      <Flex justify="space-between" align="start" gap={16} wrap="wrap">
        <div>
          <Text className="eyebrow-text">Issue Workflow</Text>
          <Title level={2} style={{ marginBottom: 4 }}>
            Issue Detection
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {selectedPlatformLabel} enriched social contents
          </Paragraph>
        </div>
        <Space>
          <Tag icon={<NodeIndexOutlined />}>Manual Trigger</Tag>
          <Tag>Celery</Tag>
        </Space>
      </Flex>

      <Row gutter={[16, 16]} style={{ marginTop: 20 }}>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Eligible</Text>
            <Title level={3}>{summary?.eligible_content_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Sudah Ada Issue</Text>
            <Title level={3}>{summary?.assigned_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Pending</Text>
            <Title level={3}>{summary?.pending_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Processing</Text>
            <Title level={3}>{summary?.processing_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Low Confidence</Text>
            <Title level={3}>{summary?.low_confidence_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Failed</Text>
            <Title level={3}>{summary?.failed_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6} xl={3}>
          <Card className="panel-card" loading={statusLoading}>
            <Text type="secondary">Embedding Done</Text>
            <Title level={3}>{summary?.embedding_completed_count ?? 0}</Title>
          </Card>
        </Col>
      </Row>

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        style={{ marginTop: 20 }}
        items={[
          {
            key: "pipeline",
            label: "Pipeline",
            children: (
              <>
                <Card className="panel-card">
                  <Flex vertical gap={16}>
                    <Alert
                      type="info"
                      showIcon
                      message="Pilih mode preview-review atau jalankan full issue detection langsung."
                      description="Run Until Cluster Preview berhenti setelah clustering untuk review manual. Run Full Issue Detection menjalankan job 5 penuh sampai generate/update issues."
                    />
                    <Form layout="inline">
                      <Form.Item label="Batch Size">
                        <InputNumber min={1} max={1000} value={batchSize} onChange={(value) => setBatchSize(value || 1)} />
                      </Form.Item>
                      <Form.Item>
                        <Checkbox checked={forceReprocess} onChange={(event) => setForceReprocess(event.target.checked)}>
                          Force reprocess
                        </Checkbox>
                      </Form.Item>
                      <Form.Item>
                        <Checkbox checked={backfillMode} onChange={(event) => setBackfillMode(event.target.checked)}>
                          Backfill mode
                        </Checkbox>
                      </Form.Item>
                      <Form.Item>
                        <Button
                          type="primary"
                          icon={<PlayCircleOutlined />}
                          loading={runningStep === "run_issue_detection_pipeline"}
                          disabled={runningStep !== null && runningStep !== "run_issue_detection_pipeline"}
                          onClick={() => void handleRun("run_issue_detection_pipeline")}
                        >
                          Run Full Issue Detection
                        </Button>
                      </Form.Item>
                      <Form.Item>
                        <Button
                          icon={<NodeIndexOutlined />}
                          loading={mergeBackfillRunning}
                          disabled={mergeBackfillRunning || (runningStep !== null && runningStep !== "merge_issue_backfill")}
                          onClick={handleRunMergeBackfill}
                        >
                          Merge Issue Backfill
                        </Button>
                      </Form.Item>
                      <Form.Item>
                        <Button
                          icon={<BranchesOutlined />}
                          loading={runningStep === "run_cluster_preview_pipeline"}
                          disabled={runningStep !== null && runningStep !== "run_cluster_preview_pipeline"}
                          onClick={() => void handleRun("run_cluster_preview_pipeline")}
                        >
                          Run Until Cluster Preview
                        </Button>
                      </Form.Item>
                    </Form>

                    <Card size="small" title="Issue Metrics">
                      <Flex justify="space-between" align="center" gap={16} wrap>
                        <Descriptions size="small" column={{ xs: 1, sm: 2, xl: 4 }}>
                          <Descriptions.Item label="Last refresh">
                            {formatDate(latestIssueMetricsJob?.finished_at || latestIssueMetricsJob?.updated_at || null)}
                          </Descriptions.Item>
                          <Descriptions.Item label="Status">
                            {latestIssueMetricsJob ? (
                              <Tag
                                color={
                                  latestIssueMetricsJob.status === "SUCCEEDED"
                                    ? "success"
                                    : latestIssueMetricsJob.status === "FAILED"
                                      ? "error"
                                      : "processing"
                                }
                              >
                                {latestIssueMetricsJob.status}
                              </Tag>
                            ) : (
                              "-"
                            )}
                          </Descriptions.Item>
                          <Descriptions.Item label="Duration">
                            {formatDurationFromDates(
                              latestIssueMetricsJob?.started_at || null,
                              latestIssueMetricsJob?.finished_at || null,
                            )}
                          </Descriptions.Item>
                          <Descriptions.Item label="Issues scored">
                            {Number(
                              latestIssueMetricsJob?.result?.processed_issues ||
                                latestIssueMetricsJob?.result?.issues_updated ||
                                0,
                            )}
                          </Descriptions.Item>
                        </Descriptions>
                        <Button
                          icon={<ReloadOutlined />}
                          loading={issueMetricsRunning}
                          disabled={issueMetricsRunning || (runningStep !== null && runningStep !== "issue_metrics_refresh")}
                          onClick={() => void handleRun("issue_metrics_refresh")}
                        >
                          Refresh Issue Metrics
                        </Button>
                      </Flex>
                    </Card>

                    {lastResponse ? (
                      <Alert
                        type="success"
                        showIcon
                        icon={<CheckCircleOutlined />}
                        message={`${stepLabel(lastResponse.step)} masuk queue. Task ${lastResponse.task_id}.`}
                        description={`${lastResponse.step === "run_cluster_preview_pipeline" ? "Preview akan terisi otomatis setelah job selesai, lalu halaman berpindah ke tab Cluster Preview. " : ""}Mode: ${lastResponse.backfill_mode ? "backfill historis" : "rutin"}${lastResponse.force_reprocess ? " · force reprocess aktif" : ""}`}
                      />
                    ) : null}
                    {error ? (
                      <Alert type="error" showIcon icon={<CloseCircleOutlined />} message={error} />
                    ) : null}
                    {latestMergeBackfillResult ? (
                      <Alert
                        type={latestMergeBackfillResult.failed > 0 ? "warning" : "success"}
                        showIcon
                        message="Merge Issue Backfill result"
                        description={
                          <Space size={[8, 8]} wrap>
                            <Tag>Processed issues: {latestMergeBackfillResult.processed_issues}</Tag>
                            <Tag>Candidate pairs: {latestMergeBackfillResult.candidate_pairs}</Tag>
                            <Tag color="success">Auto merged: {latestMergeBackfillResult.auto_merged}</Tag>
                            <Tag color="warning">Do not merge: {latestMergeBackfillResult.do_not_merge}</Tag>
                            <Tag color={latestMergeBackfillResult.failed > 0 ? "error" : "default"}>Failed: {latestMergeBackfillResult.failed}</Tag>
                          </Space>
                        }
                      />
                    ) : null}
                  </Flex>
                </Card>

                <Card className="panel-card" style={{ marginTop: 16 }}>
                  <Collapse
                    ghost
                    items={[
                      {
                        key: "manual-steps",
                        label: (
                          <Space>
                            <BranchesOutlined />
                            <span>Advanced manual steps</span>
                          </Space>
                        ),
                        children: (
                          <Flex vertical gap={12}>
                            {STEP_CONFIGS.map((item) => (
                              <Flex key={item.step} align="center" justify="space-between" gap={16} wrap="wrap">
                                <div>
                                  <Text strong>{item.label}</Text>
                                  <Paragraph type="secondary" style={{ margin: 0 }}>
                                    {item.description}
                                  </Paragraph>
                                </div>
                                <Button
                                  icon={<ReloadOutlined />}
                                  loading={runningStep === item.step}
                                  onClick={() => void handleRun(item.step)}
                                >
                                  Run
                                </Button>
                              </Flex>
                            ))}
                          </Flex>
                        ),
                      },
                    ]}
                  />
                </Card>

                <Card
                  className="panel-card"
                  title="Recent Jobs"
                  extra={
                    <Space>
                      <Button icon={<ClusterOutlined />} loading={statusLoading} onClick={() => void refreshStatus()}>
                        Refresh Summary
                      </Button>
                      <Button icon={<ReloadOutlined />} loading={jobsLoading} onClick={() => void refreshJobs()}>
                        Refresh Jobs
                      </Button>
                    </Space>
                  }
                  style={{ marginTop: 16 }}
                >
                  <Table
                    rowKey="job_id"
                    size="small"
                    loading={jobsLoading}
                    dataSource={jobs}
                    pagination={false}
                    columns={jobColumns}
                  />
                </Card>
              </>
            ),
          },
          {
            key: "cluster-preview",
            label: "Cluster Preview",
            children: (
              <Flex vertical gap={16}>
                <Card className="panel-card">
                  <Alert
                    type="info"
                    showIcon
                    message="Review cluster hasil run terakhir, lalu generate issue dari cluster yang sudah layak."
                    description="Generate Selected memakai cluster yang dicentang. Generate All memakai semua cluster status PREVIEW dari snapshot terbaru."
                  />
                </Card>

                <Row gutter={[16, 16]}>
                  <Col xs={24} md={8}>
                    <Card className="panel-card" loading={clusterPreviewLoading}>
                      <Text type="secondary">Pending Clusters</Text>
                      <Title level={3}>{clusterPreview?.cluster_count ?? 0}</Title>
                    </Card>
                  </Col>
                  <Col xs={24} md={8}>
                    <Card className="panel-card" loading={clusterPreviewLoading}>
                      <Text type="secondary">Clustered Contents</Text>
                      <Title level={3}>{clusterPreview?.content_count ?? 0}</Title>
                    </Card>
                  </Col>
                  <Col xs={24} md={8}>
                    <Card className="panel-card" loading={clusterPreviewLoading}>
                      <Text type="secondary">View Mode</Text>
                      <Title level={4} style={{ marginBottom: 0 }}>
                        Overview + Detail
                      </Title>
                    </Card>
                  </Col>
                </Row>

                <Card
                  className="panel-card"
                  title="Cluster Landscape"
                  extra={
                    <Space>
                      <InputNumber
                        min={1}
                        max={100}
                        value={previewLimit}
                        onChange={(value) => setPreviewLimit(value || 1)}
                        addonBefore="Limit"
                        style={{ width: 140 }}
                      />
                      <Button icon={<ReloadOutlined />} loading={clusterPreviewLoading} onClick={() => void refreshClusterPreview()}>
                        Refresh Preview
                      </Button>
                      <Button
                        icon={<BranchesOutlined />}
                        disabled={!selectedPreviewClusterIds.length || !clusterPreview?.cluster_run_id}
                        loading={runningStep === "generate_cluster_preview_issues"}
                        onClick={() => void handleGeneratePreviewClusters(selectedPreviewClusterIds)}
                      >
                        Generate Selected
                      </Button>
                      <Button
                        type="primary"
                        icon={<ClusterOutlined />}
                        disabled={!clusterPreview?.items?.length || !clusterPreview?.cluster_run_id}
                        loading={runningStep === "generate_cluster_preview_issues"}
                        onClick={() => void handleGeneratePreviewClusters(null)}
                      >
                        Generate All
                      </Button>
                    </Space>
                  }
                >
                  <Flex vertical gap={16}>
                    {clusterPreview?.items?.length ? (
                      <Space size={[8, 8]} wrap>
                        {clusterPreview.items.slice(0, 10).map((item) => {
                          const meta = previewClusterMeta.get(item.cluster_id);
                          return (
                            <Tag key={item.cluster_id} color={meta ? undefined : "default"} style={meta ? { borderColor: meta.color, color: meta.color } : undefined}>
                              {meta?.shortLabel || "Cluster"} · {item.primary_topic}
                            </Tag>
                          );
                        })}
                        {clusterPreview.items.length > 10 ? <Tag>+{clusterPreview.items.length - 10} cluster lain</Tag> : null}
                      </Space>
                    ) : null}
                    {previewChartOption ? (
                      <ReactECharts option={previewChartOption} style={{ height: 420, width: "100%" }} notMerge lazyUpdate />
                    ) : (
                      <Text type="secondary">Belum ada cluster preview. Jalankan sampai tahap clustering untuk melihat bentuk cluster sebelum generate issues.</Text>
                    )}
                    <Text type="secondary">
                      Setiap titik mewakili satu content. Warna hanya untuk membedakan cluster secara cepat; detail lengkap ada di tabel bawah.
                    </Text>
                  </Flex>
                </Card>

                <Card className="panel-card" title="Pending Cluster List">
                  <Table
                    rowKey="cluster_id"
                    size="small"
                    loading={clusterPreviewLoading}
                    dataSource={clusterPreview?.items ?? []}
                    rowSelection={{
                      selectedRowKeys: selectedPreviewClusterIds,
                      onChange: (keys) => setSelectedPreviewClusterIds(keys.map(String)),
                      getCheckboxProps: (item) => ({
                        disabled: item.status !== "PREVIEW",
                      }),
                    }}
                    columns={previewClusterColumns}
                    pagination={{ pageSize: 8 }}
                    scroll={{ x: 980 }}
                  />
                </Card>
              </Flex>
            ),
          },
          {
            key: "issues",
            label: "Issues",
            children: (
              <Card
                className="panel-card"
                title="Detected Issues"
                extra={
                  <Space wrap>
                    <Input.Search
                      allowClear
                      placeholder="Search issues"
                      style={{ width: 280 }}
                      value={issueSearch}
                      onChange={(event) => {
                        setIssueSearch(event.target.value);
                        if (!event.target.value && appliedIssueSearch) {
                          applyIssueSearch("");
                        }
                      }}
                      onSearch={applyIssueSearch}
                    />
                    <Button icon={<ReloadOutlined />} loading={issuesLoading} onClick={() => void refreshIssues()}>
                      Refresh Issues
                    </Button>
                  </Space>
                }
              >
                <Table
                  rowKey="id"
                  size="small"
                  loading={issuesLoading}
                  dataSource={issues}
                  columns={issueColumns}
                  pagination={{ pageSize: 10 }}
                  scroll={{ x: 1320 }}
                />
              </Card>
            ),
          },
          {
            key: "merge-history",
            label: "Merge History",
            children: (
              <Card
                className="panel-card"
                title="Merge History"
                extra={
                  <Button icon={<ReloadOutlined />} loading={mergeHistoryLoading} onClick={() => void refreshMergeHistory()}>
                    Refresh History
                  </Button>
                }
              >
                <Table
                  rowKey="id"
                  size="small"
                  loading={mergeHistoryLoading}
                  dataSource={mergeHistory}
                  columns={mergeHistoryColumns}
                  pagination={{ pageSize: 10 }}
                  scroll={{ x: 1120 }}
                />
              </Card>
            ),
          },
        ]}
      />

      <Drawer
        open={Boolean(selectedPreviewCluster) || previewClusterDetailLoading}
        title={selectedPreviewCluster?.cluster_id || "Detail Cluster Preview"}
        width="min(1100px, 100vw)"
        onClose={() => setSelectedPreviewCluster(null)}
        extra={
          selectedPreviewCluster ? (
            <Button
              type="primary"
              icon={<BranchesOutlined />}
              disabled={selectedPreviewCluster.status !== "PREVIEW" || !selectedPreviewCluster.cluster_run_id}
              loading={runningStep === "generate_cluster_preview_issues"}
              onClick={() => void handleGeneratePreviewClusters([selectedPreviewCluster.cluster_id])}
            >
              Generate This Cluster
            </Button>
          ) : null
        }
      >
        {selectedPreviewCluster ? (
          <Flex vertical gap={16}>
            <Descriptions bordered column={1} size="small">
              <Descriptions.Item label="Topic">
                <Space size={4} wrap>
                  <Tag color="blue">{selectedPreviewCluster.primary_topic}</Tag>
                  {selectedPreviewCluster.subtopic ? <Tag>{selectedPreviewCluster.subtopic}</Tag> : null}
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="Members">{selectedPreviewCluster.member_count}</Descriptions.Item>
              <Descriptions.Item label="Preview Label">
                {previewClusterMeta.get(selectedPreviewCluster.cluster_id)?.shortLabel || selectedPreviewCluster.cluster_id}
              </Descriptions.Item>
              <Descriptions.Item label="Status">
                <Tag color={clusterStatusColor(selectedPreviewCluster.status)}>{selectedPreviewCluster.status}</Tag>
              </Descriptions.Item>
              {selectedPreviewCluster.rejection_reason ? (
                <Descriptions.Item label="Rejection Reason">{selectedPreviewCluster.rejection_reason}</Descriptions.Item>
              ) : null}
              <Descriptions.Item label="Mean Similarity">{formatMetric(selectedPreviewCluster.mean_similarity)}</Descriptions.Item>
              <Descriptions.Item label="P10 Similarity">{formatMetric(selectedPreviewCluster.p10_similarity)}</Descriptions.Item>
              <Descriptions.Item label="Mean Probability">{formatMetric(selectedPreviewCluster.mean_cluster_probability, 3)}</Descriptions.Item>
              <Descriptions.Item label="Max Outlier">{formatMetric(selectedPreviewCluster.max_cluster_outlier_score, 3)}</Descriptions.Item>
            </Descriptions>

            <Card className="panel-card" size="small" title="Representative Captions">
              <Flex vertical gap={8}>
                {selectedPreviewCluster.representative_captions.map((caption, index) => (
                  <Text key={`${index}-${caption.slice(0, 16)}`}>{caption}</Text>
                ))}
              </Flex>
            </Card>

            <Card className="panel-card" size="small" title="Cluster Scatter">
              {previewClusterDetailChartOption ? (
                <ReactECharts option={previewClusterDetailChartOption} style={{ height: 420, width: "100%" }} notMerge lazyUpdate />
              ) : (
                <Text type="secondary">Visualisasi cluster belum tersedia.</Text>
              )}
            </Card>

            <Card className="panel-card" size="small" title="Cluster Members">
              <Table
                rowKey="content_id"
                size="small"
                loading={previewClusterDetailLoading}
                dataSource={selectedPreviewCluster.members}
                columns={previewClusterMemberColumns}
                pagination={{ pageSize: 8 }}
                scroll={{ x: 1100 }}
              />
            </Card>
          </Flex>
        ) : null}
      </Drawer>

      <Drawer
        open={Boolean(selectedIssue) || issueDetailLoading}
        title={selectedIssue?.issue_name || "Detail Issue"}
        width="min(980px, 100vw)"
        onClose={() => setSelectedIssue(null)}
      >
        {selectedIssue ? (
          <Flex vertical gap={16}>
            <Descriptions bordered column={1} size="small">
              <Descriptions.Item label="Canonical Event Summary">
                {selectedIssue.canonical_event_summary || "-"}
              </Descriptions.Item>
              <Descriptions.Item label="Scope">
                <Tag color="purple">{selectedIssue.issue_scope}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="Status">
                <Tag color={selectedIssue.status === "ACTIVE" ? "success" : "default"}>{selectedIssue.status}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="Topic">
                <Space size={4} wrap>
                  <Tag color="blue">{selectedIssue.primary_topic}</Tag>
                  {selectedIssue.subtopic ? <Tag>{selectedIssue.subtopic}</Tag> : null}
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="Event Type">{selectedIssue.event_type || "-"}</Descriptions.Item>
              <Descriptions.Item label="Main Entity">{selectedIssue.main_entity || "-"}</Descriptions.Item>
              <Descriptions.Item label="Location">{selectedIssue.location || "-"}</Descriptions.Item>
              <Descriptions.Item label="Event Date">
                {formatDateOnly(selectedIssue.event_date)}
              </Descriptions.Item>
              <Descriptions.Item label="Content Count">{selectedIssue.content_count}</Descriptions.Item>
              <Descriptions.Item label="Growth">
                <Space size={6} wrap>
                  <Tag color={growthLevelColor(selectedIssue.growth_level)}>{selectedIssue.growth_level}</Tag>
                  <Text>{formatMetric(selectedIssue.growth_rate, 2)}x</Text>
                  <Text type="secondary">
                    {selectedIssue.current_window_count} now / {selectedIssue.previous_window_count} prev
                  </Text>
                  <Text type="secondary">
                    {selectedIssue.absolute_growth >= 0 ? "+" : ""}
                    {selectedIssue.absolute_growth}
                  </Text>
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="Priority Score">{formatMetric(selectedIssue.priority_score, 3)}</Descriptions.Item>
              <Descriptions.Item label="Metric Scores">
                <Space size={[6, 6]} wrap>
                  <Tag>Growth {formatMetric(selectedIssue.growth_score, 3)}</Tag>
                  <Tag>Volume {formatMetric(selectedIssue.volume_score, 3)}</Tag>
                  <Tag>Engagement {formatMetric(selectedIssue.engagement_score, 3)}</Tag>
                  <Tag>Recency {formatMetric(selectedIssue.recency_score, 3)}</Tag>
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="Metrics Calculated At">
                {selectedIssue.metrics_calculated_at ? formatDate(selectedIssue.metrics_calculated_at) : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="First Seen">{new Date(selectedIssue.first_seen_at).toLocaleString()}</Descriptions.Item>
              <Descriptions.Item label="Last Seen">{new Date(selectedIssue.last_seen_at).toLocaleString()}</Descriptions.Item>
              <Descriptions.Item label="Prompt Version">{selectedIssue.prompt_version}</Descriptions.Item>
            </Descriptions>

            {selectedIssue.cluster_diagnostics ? (
              <Row gutter={[12, 12]}>
                <Col xs={12} md={6}>
                  <Card className="panel-card" size="small">
                    <Text type="secondary">Mean Similarity</Text>
                    <Title level={4} style={{ margin: 0 }}>
                      {formatMetric(selectedIssue.cluster_diagnostics.mean_similarity)}
                    </Title>
                  </Card>
                </Col>
                <Col xs={12} md={6}>
                  <Card className="panel-card" size="small">
                    <Text type="secondary">P10 Similarity</Text>
                    <Title level={4} style={{ margin: 0 }}>
                      {formatMetric(selectedIssue.cluster_diagnostics.p10_similarity)}
                    </Title>
                  </Card>
                </Col>
                <Col xs={12} md={6}>
                  <Card className="panel-card" size="small">
                    <Text type="secondary">Mean Prob.</Text>
                    <Title level={4} style={{ margin: 0 }}>
                      {formatMetric(selectedIssue.cluster_diagnostics.mean_cluster_probability, 3)}
                    </Title>
                  </Card>
                </Col>
                <Col xs={12} md={6}>
                  <Card className="panel-card" size="small">
                    <Text type="secondary">Max Outlier</Text>
                    <Title level={4} style={{ margin: 0 }}>
                      {formatMetric(selectedIssue.cluster_diagnostics.max_cluster_outlier_score, 3)}
                    </Title>
                  </Card>
                </Col>
                <Col span={24}>
                  <Card className="panel-card" size="small" title="Assignment Diagnostics">
                    <Flex vertical gap={12}>
                      <Space size={[8, 8]} wrap>
                        <Tag color="green">ASSIGNED {selectedIssue.cluster_diagnostics.assigned_count}</Tag>
                        <Tag color="gold">LOW_CONFIDENCE {selectedIssue.cluster_diagnostics.low_confidence_count}</Tag>
                        <Tag>PENDING {selectedIssue.cluster_diagnostics.pending_count}</Tag>
                        <Tag color="red">FAILED {selectedIssue.cluster_diagnostics.failed_count}</Tag>
                      </Space>
                      <div>
                        <Text strong>Event Consistency</Text>
                        <div style={{ marginTop: 8 }}>
                          <Space size={[8, 8]} wrap>
                            {Object.entries(selectedIssue.cluster_diagnostics.consistency_counts).map(([key, value]) => (
                              <Tag key={key} color={consistencyColor(key)}>
                                {key} {value}
                              </Tag>
                            ))}
                          </Space>
                        </div>
                      </div>
                      <div>
                        <Text strong>Similarity Source</Text>
                        <div style={{ marginTop: 8 }}>
                          <Space size={[8, 8]} wrap>
                            {Object.entries(selectedIssue.cluster_diagnostics.similarity_source_counts).map(([key, value]) => (
                              <Tag key={key}>{key} {value}</Tag>
                            ))}
                          </Space>
                        </div>
                      </div>
                    </Flex>
                  </Card>
                </Col>
              </Row>
            ) : null}

            <Tabs
              items={[
                {
                  key: "contents",
                  label: "Contents",
                  children: (
                    <Card className="panel-card" size="small" title="Assigned Contents">
                      <Table
                        rowKey="content_id"
                        size="small"
                        loading={issueDetailLoading}
                        dataSource={selectedIssue.contents}
                        columns={issueContentColumns}
                        pagination={{ pageSize: 8 }}
                        scroll={{ x: 1720 }}
                      />
                    </Card>
                  ),
                },
                {
                  key: "cluster-view",
                  label: "Cluster View",
                  children: (
                    <Card className="panel-card" size="small" title="Cluster Projection">
                      {clusterChartOption ? (
                        <ReactECharts option={clusterChartOption} style={{ height: 420, width: "100%" }} notMerge lazyUpdate />
                      ) : (
                        <Text type="secondary">Visualisasi cluster belum tersedia untuk issue ini.</Text>
                      )}
                    </Card>
                  ),
                },
              ]}
            />
          </Flex>
        ) : null}
      </Drawer>
    </div>
  );
}
