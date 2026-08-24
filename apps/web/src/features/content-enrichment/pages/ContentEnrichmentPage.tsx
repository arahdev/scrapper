import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { Alert, Button, Card, Col, Flex, Form, InputNumber, Row, Space, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  getContentEnrichmentStatus,
  runContentEnrichment,
  type ContentEnrichmentItem,
  type ContentEnrichmentStatus,
  type PlatformName,
  type SocialPlatform,
} from "../../../lib/api";
import { formatDate, platformLabel } from "../../../lib/app-helpers";

const { Paragraph, Text, Title } = Typography;
const AUTO_REFRESH_INTERVAL_MS = 60_000;
const MAX_CONTENT_PER_BATCH = 15;

export type ContentEnrichmentPageProps = {
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
};

function statusColor(status: ContentEnrichmentItem["enrichment_status"]) {
  if (status === "DONE") {
    return "success";
  }
  if (status === "SKIPPED") {
    return "default";
  }
  if (status === "FAILED") {
    return "error";
  }
  if (status === "PROCESSING") {
    return "processing";
  }
  return "warning";
}

export default function ContentEnrichmentPage({
  activePlatform,
  platforms,
}: ContentEnrichmentPageProps) {
  const [batchCount, setBatchCount] = useState(5);
  const [batchSize, setBatchSize] = useState(15);
  const [status, setStatus] = useState<ContentEnrichmentStatus | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const isAutoRefreshingRef = useRef(false);

  const loadStatus = useCallback(async (options: { silent?: boolean } = {}) => {
    if (!options.silent) {
      setIsLoading(true);
    }
    setError(null);
    try {
      setStatus(await getContentEnrichmentStatus(activePlatform));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil status content enrichment.");
    } finally {
      if (!options.silent) {
        setIsLoading(false);
      }
    }
  }, [activePlatform]);

  async function handleRun() {
    setIsRunning(true);
    setError(null);
    setStatusMessage(null);
    try {
      const response = await runContentEnrichment({
        platform: activePlatform,
        batch_count: batchCount,
        batch_size: batchSize,
      });
      setStatus(response);
      setStatusMessage(
        `Masuk queue: ${response.requested_batches} batch, ukuran batch ${response.batch_size}. Task ${response.task_id}.`,
      );
      void loadStatus();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Content enrichment gagal dijalankan.");
    } finally {
      setIsRunning(false);
    }
  }

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  const summary = status?.summary;
  const notEnrichedCount = summary
    ? Math.max(
        0,
        summary.eligible_content_count - summary.done_count - summary.skipped_count,
      )
    : 0;
  const requestedContentCount = batchCount * batchSize;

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

  const columns: ColumnsType<ContentEnrichmentItem> = [
    {
      title: "Content ID",
      dataIndex: "social_content_id",
      key: "social_content_id",
      width: 120,
    },
    {
      title: "Status",
      dataIndex: "enrichment_status",
      key: "enrichment_status",
      width: 130,
      render: (value: ContentEnrichmentItem["enrichment_status"]) => (
        <Tag color={statusColor(value)}>{value}</Tag>
      ),
    },
    {
      title: "Result",
      key: "result",
      width: 240,
      render: (_, row) => {
        if (row.enrichment_status === "FAILED") {
          return <Text type="danger">{row.error_message || "FAILED"}</Text>;
        }
        if (row.should_enrich === false) {
          return <Tag>{row.skip_reason}</Tag>;
        }
        if (row.primary_topic) {
          return (
            <Space size={4} wrap>
              <Tag color="blue">{row.primary_topic}</Tag>
              <Tag>{row.subtopic}</Tag>
            </Space>
          );
        }
        return "-";
      },
    },
    {
      title: "Caption Clean",
      dataIndex: "caption_clean",
      key: "caption_clean",
      ellipsis: true,
      render: (value: string | null) => value || "-",
    },
    {
      title: "Processed",
      dataIndex: "processed_at",
      key: "processed_at",
      width: 180,
      render: (value: string | null) => formatDate(value),
    },
  ];

  return (
    <div className="page-section">
      <Flex justify="space-between" align="start" gap={16} wrap="wrap">
        <div>
          <Text className="eyebrow-text">LLM Workflow</Text>
          <Title level={2} style={{ marginBottom: 4 }}>
            Content Enrichment
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {platformLabel(activePlatform, platforms)} social_contents.caption_clean
          </Paragraph>
        </div>
        <Space>
          <Tag icon={<ApiOutlined />}>{status?.provider || "provider"}</Tag>
          <Tag>{status?.model || "model"}</Tag>
        </Space>
      </Flex>

      <Row gutter={[16, 16]} style={{ marginTop: 20 }}>
        <Col xs={24} sm={12} lg={4}>
          <Card className="panel-card">
            <Text type="secondary">Eligible</Text>
            <Title level={3}>{summary?.eligible_content_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={4}>
          <Card className="panel-card">
            <Text type="secondary">Belum Enrich</Text>
            <Title level={3}>{notEnrichedCount}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={4}>
          <Card className="panel-card">
            <Text type="secondary">Done</Text>
            <Title level={3}>{summary?.done_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={4}>
          <Card className="panel-card">
            <Text type="secondary">Skipped</Text>
            <Title level={3}>{summary?.skipped_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={4}>
          <Card className="panel-card">
            <Text type="secondary">Processing</Text>
            <Title level={3}>{summary?.processing_count ?? 0}</Title>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={4}>
          <Card className="panel-card">
            <Text type="secondary">Failed</Text>
            <Title level={3}>{summary?.failed_count ?? 0}</Title>
          </Card>
        </Col>
      </Row>

      <Card className="panel-card" title="Batch Control" style={{ marginTop: 16 }}>
        <Flex vertical gap={16}>
          <Form layout="vertical" className="batch-control-form">
            <Row gutter={[16, 16]} align="bottom">
              <Col xs={24} sm={8} md={6} xl={4}>
                <Form.Item label="Jumlah Batch" style={{ marginBottom: 0 }}>
                  <InputNumber
                    min={1}
                    max={20}
                    value={batchCount}
                    onChange={(value) => setBatchCount(value || 1)}
                    style={{ width: "100%" }}
                  />
                </Form.Item>
              </Col>
              <Col xs={24} sm={8} md={6} xl={4}>
                <Form.Item label="Konten per Batch" style={{ marginBottom: 0 }}>
                  <InputNumber
                    min={1}
                    max={MAX_CONTENT_PER_BATCH}
                    value={batchSize}
                    onChange={(value) => setBatchSize(value || 1)}
                    style={{ width: "100%" }}
                  />
                </Form.Item>
              </Col>
              <Col xs={24} sm={8} md={12} xl={16}>
                <Space wrap className="batch-control-actions">
                  <Button icon={<ReloadOutlined />} loading={isLoading} onClick={() => void loadStatus()}>
                    Refresh
                  </Button>
                  <Button type="primary" icon={<ThunderboltOutlined />} loading={isRunning} onClick={() => void handleRun()}>
                    Run
                  </Button>
                </Space>
              </Col>
            </Row>
          </Form>

          <div className="batch-run-summary">
            <Text strong>Hingga {requestedContentCount} konten per run</Text>
            <Text type="secondary">
              Maks. {MAX_CONTENT_PER_BATCH} konten per batch agar proses AI tetap stabil. Untuk volume lebih besar,
              tambah jumlah batch.
            </Text>
          </div>

          {statusMessage ? (
            <Alert type="success" showIcon icon={<CheckCircleOutlined />} message={statusMessage} />
          ) : null}
          {error ? (
            <Alert type="error" showIcon icon={<CloseCircleOutlined />} message={error} />
          ) : null}
        </Flex>
      </Card>

      <Card className="panel-card" title="Recent Enrichments" style={{ marginTop: 16 }}>
        <Table
          rowKey="social_content_id"
          loading={isLoading}
          columns={columns}
          dataSource={status?.recent_items || []}
          pagination={false}
          scroll={{ x: 900 }}
        />
      </Card>
    </div>
  );
}
