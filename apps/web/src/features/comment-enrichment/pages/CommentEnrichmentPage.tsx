import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  RetweetOutlined,
} from "@ant-design/icons";
import { Alert, Button, Card, Checkbox, Col, Descriptions, Flex, Form, InputNumber, Modal, Progress, Row, Space, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  forceReprocessCommentEnrichment,
  getCommentEnrichmentStatus,
  retryFailedCommentEnrichment,
  runCommentEnrichment,
  type CommentEnrichmentItem,
  type CommentEnrichmentStep,
  type CommentEnrichmentStepStatus,
  type CommentEnrichmentStatus,
  type PlatformName,
  type SocialPlatform,
} from "../../../lib/api";
import { formatDate, platformLabel } from "../../../lib/app-helpers";

const { Paragraph, Text, Title } = Typography;
const AUTO_REFRESH_INTERVAL_MS = 30_000;
const STEP_OPTIONS: Array<{ label: string; value: CommentEnrichmentStep }> = [
  { label: "Sentiment", value: "sentiment" },
  { label: "Emotion", value: "emotion" },
  { label: "Embedding", value: "embedding" },
];

export type CommentEnrichmentPageProps = {
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
};

function statusColor(status: CommentEnrichmentStepStatus | string) {
  if (status === "DONE" || status === "SUCCEEDED") {
    return "success";
  }
  if (status === "FAILED") {
    return "error";
  }
  if (status === "SKIPPED") {
    return "default";
  }
  if (status === "PROCESSING" || status === "RUNNING" || status === "QUEUED") {
    return "processing";
  }
  return "warning";
}

function stepLabel(step: string | null | undefined) {
  if (!step) {
    return "-";
  }
  if (step === "sentiment") {
    return "Sentiment";
  }
  if (step === "emotion") {
    return "Emotion";
  }
  if (step === "embedding") {
    return "Embedding";
  }
  if (step === "completed") {
    return "Completed";
  }
  return step;
}

function scoreText(value: number | null | undefined) {
  return value == null ? "-" : value.toFixed(3);
}

export default function CommentEnrichmentPage({
  activePlatform,
  platforms,
}: CommentEnrichmentPageProps) {
  const [maxItems, setMaxItems] = useState(300);
  const [steps, setSteps] = useState<CommentEnrichmentStep[]>(["sentiment", "emotion", "embedding"]);
  const [forceReprocess, setForceReprocess] = useState(false);
  const [status, setStatus] = useState<CommentEnrichmentStatus | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [runningAction, setRunningAction] = useState<"run" | "force" | "retry" | null>(null);
  const isAutoRefreshingRef = useRef(false);

  const loadStatus = useCallback(async (options: { silent?: boolean } = {}) => {
    if (!options.silent) {
      setIsLoading(true);
    }
    setError(null);
    try {
      setStatus(await getCommentEnrichmentStatus(activePlatform));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil status comment enrichment.");
    } finally {
      if (!options.silent) {
        setIsLoading(false);
      }
    }
  }, [activePlatform]);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    const intervalId = window.setInterval(() => {
      if (isAutoRefreshingRef.current) {
        return;
      }
      isAutoRefreshingRef.current = true;
      void loadStatus({ silent: true }).finally(() => {
        isAutoRefreshingRef.current = false;
      });
    }, AUTO_REFRESH_INTERVAL_MS);

    return () => window.clearInterval(intervalId);
  }, [loadStatus]);

  const currentJob = status?.current_job ?? null;
  const summary = status?.summary;
  const isJobActive = currentJob?.status === "RUNNING" || currentJob?.status === "QUEUED";

  const payload = useMemo(
    () => ({
      platform: activePlatform,
      max_items: maxItems,
      steps,
      force_reprocess: forceReprocess,
    }),
    [activePlatform, forceReprocess, maxItems, steps],
  );

  async function dispatchRun(action: "run" | "force" | "retry") {
    if (!steps.length) {
      setError("Pilih minimal satu step.");
      return;
    }
    setRunningAction(action);
    setError(null);
    setStatusMessage(null);
    try {
      const response =
        action === "retry"
          ? await retryFailedCommentEnrichment(payload)
          : action === "force"
            ? await forceReprocessCommentEnrichment(payload)
            : await runCommentEnrichment({ ...payload, force_reprocess: false });
      setStatusMessage(`Masuk queue: ${response.requested_max_items} comment, step ${response.requested_steps.join(", ")}. Task ${response.task_id}.`);
      void loadStatus();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Comment enrichment gagal dijalankan.");
    } finally {
      setRunningAction(null);
    }
  }

  function confirmRun(action: "run" | "force" | "retry") {
    const title =
      action === "retry"
        ? "Retry Failed"
        : action === "force"
          ? "Force Reprocess"
          : "Run Comment Enrichment";
    Modal.confirm({
      title,
      content: `${maxItems} comment, step ${steps.join(", ")}.`,
      okText: "Run",
      onOk: () => dispatchRun(action),
    });
  }

  const columns: ColumnsType<CommentEnrichmentItem> = [
    {
      title: "Comment ID",
      dataIndex: "comment_id",
      key: "comment_id",
      width: 120,
    },
    {
      title: "Sentiment",
      key: "sentiment",
      width: 180,
      render: (_, row) => (
        <Space size={4} wrap>
          <Tag color={statusColor(row.sentiment_status)}>{row.sentiment_status}</Tag>
          {row.sentiment ? <Tag>{row.sentiment}</Tag> : null}
          {row.sentiment_score != null ? <Text type="secondary">{scoreText(row.sentiment_score)}</Text> : null}
        </Space>
      ),
    },
    {
      title: "Emotion",
      key: "emotion",
      width: 170,
      render: (_, row) => (
        <Space size={4} wrap>
          <Tag color={statusColor(row.emotion_status)}>{row.emotion_status}</Tag>
          {row.emotion ? <Tag>{row.emotion}</Tag> : null}
        </Space>
      ),
    },
    {
      title: "Embedding",
      dataIndex: "embedding_status",
      key: "embedding_status",
      width: 130,
      render: (value: CommentEnrichmentStepStatus) => <Tag color={statusColor(value)}>{value}</Tag>,
    },
    {
      title: "Comment",
      dataIndex: "comment_text",
      key: "comment_text",
      ellipsis: true,
      render: (value: string | null) => value || "-",
    },
    {
      title: "Updated",
      dataIndex: "updated_at",
      key: "updated_at",
      width: 180,
      render: (value: string | null) => formatDate(value),
    },
  ];

  return (
    <div className="page-section">
      <Flex justify="space-between" align="start" gap={16} wrap="wrap">
        <div>
          <Text className="eyebrow-text">AI Workflow</Text>
          <Title level={2} style={{ marginBottom: 4 }}>
            Comment Enrichment
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {platformLabel(activePlatform, platforms)} social_comments.comment_text
          </Paragraph>
        </div>
        {currentJob ? <Tag color={statusColor(currentJob.status)}>{currentJob.status}</Tag> : null}
      </Flex>

      <Row gutter={[16, 16]} style={{ marginTop: 20 }}>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Text type="secondary">Total Comments</Text>
            <Title level={3}>{summary?.total_comments ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Text type="secondary">Pending Enrichment</Text>
            <Title level={3}>{summary?.pending_enrichment ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Text type="secondary">Processed</Text>
            <Title level={3}>{summary?.processed ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Text type="secondary">Failed</Text>
            <Title level={3}>{summary?.failed ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Text type="secondary">Skipped</Text>
            <Title level={3}>{summary?.skipped ?? 0}</Title>
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        {(["sentiment", "emotion", "embedding"] as const).map((step) => {
          const item = summary?.[step];
          return (
            <Col xs={24} md={8} key={step}>
              <Card className="panel-card" title={stepLabel(step)}>
                <Descriptions size="small" column={1}>
                  <Descriptions.Item label="Pending">{item?.pending ?? 0}</Descriptions.Item>
                  <Descriptions.Item label="Done">{item?.done ?? 0}</Descriptions.Item>
                  <Descriptions.Item label="Failed">{item?.failed ?? 0}</Descriptions.Item>
                  <Descriptions.Item label="Skipped">{item?.skipped ?? 0}</Descriptions.Item>
                </Descriptions>
              </Card>
            </Col>
          );
        })}
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={10}>
          <Card className="panel-card" title="Current Job Status">
            {currentJob ? (
              <Flex vertical gap={14}>
                <Space wrap>
                  <Tag color={statusColor(currentJob.status)}>{currentJob.status}</Tag>
                  <Tag>{currentJob.run_mode}</Tag>
                  {currentJob.force_reprocess ? <Tag color="warning">FORCE</Tag> : null}
                  {currentJob.retry_failed ? <Tag color="processing">RETRY FAILED</Tag> : null}
                </Space>
                <Progress percent={Math.round(currentJob.progress_percentage)} status={currentJob.status === "FAILED" ? "exception" : isJobActive ? "active" : "normal"} />
                <Descriptions size="small" column={1}>
                  <Descriptions.Item label="Current Step">{stepLabel(currentJob.current_step)}</Descriptions.Item>
                  <Descriptions.Item label="Processed">{currentJob.processed} / {currentJob.selected}</Descriptions.Item>
                  <Descriptions.Item label="Failed">{currentJob.failed}</Descriptions.Item>
                  <Descriptions.Item label="Started">{formatDate(currentJob.started_at || null)}</Descriptions.Item>
                  <Descriptions.Item label="Finished">{formatDate(currentJob.finished_at || null)}</Descriptions.Item>
                  <Descriptions.Item label="Duration">{currentJob.duration || "-"}</Descriptions.Item>
                </Descriptions>
                {currentJob.error_message ? <Alert type="error" showIcon message={currentJob.error_message} /> : null}
              </Flex>
            ) : (
              <Text type="secondary">-</Text>
            )}
          </Card>
        </Col>

        <Col xs={24} xl={14}>
          <Card className="panel-card" title="Manual Run Controls">
            <Flex vertical gap={16}>
              <Form layout="vertical">
                <Row gutter={[16, 16]}>
                  <Col xs={24} sm={8}>
                    <Form.Item label="Max Items" style={{ marginBottom: 0 }}>
                      <InputNumber min={1} max={10000} value={maxItems} onChange={(value) => setMaxItems(value || 1)} style={{ width: "100%" }} />
                    </Form.Item>
                  </Col>
                  <Col xs={24} sm={16}>
                    <Form.Item label="Steps" style={{ marginBottom: 0 }}>
                      <Checkbox.Group
                        options={STEP_OPTIONS}
                        value={steps}
                        onChange={(value) => setSteps(value as CommentEnrichmentStep[])}
                      />
                    </Form.Item>
                  </Col>
                </Row>
                <Form.Item style={{ margin: "16px 0 0" }}>
                  <Checkbox checked={forceReprocess} onChange={(event) => setForceReprocess(event.target.checked)}>
                    Force Reprocess
                  </Checkbox>
                </Form.Item>
              </Form>

              <Space wrap>
                <Button icon={<ReloadOutlined />} loading={isLoading} onClick={() => void loadStatus()}>
                  Refresh
                </Button>
                <Button
                  type="primary"
                  icon={<PlayCircleOutlined />}
                  loading={runningAction === "run"}
                  disabled={isJobActive}
                  onClick={() => confirmRun(forceReprocess ? "force" : "run")}
                >
                  Run Comment Enrichment
                </Button>
                <Button
                  icon={<RetweetOutlined />}
                  loading={runningAction === "retry"}
                  disabled={isJobActive}
                  onClick={() => confirmRun("retry")}
                >
                  Retry Failed
                </Button>
              </Space>

              {statusMessage ? (
                <Alert type="success" showIcon icon={<CheckCircleOutlined />} message={statusMessage} />
              ) : null}
              {error ? (
                <Alert type="error" showIcon icon={<CloseCircleOutlined />} message={error} />
              ) : null}
            </Flex>
          </Card>
        </Col>
      </Row>

      <Card className="panel-card" title="Recent Comment Enrichments" style={{ marginTop: 16 }}>
        <Table
          rowKey="comment_id"
          loading={isLoading}
          columns={columns}
          dataSource={status?.recent_items || []}
          pagination={false}
          scroll={{ x: 980 }}
        />
      </Card>
    </div>
  );
}
