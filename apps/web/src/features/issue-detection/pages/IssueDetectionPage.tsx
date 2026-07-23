import { useEffect, useMemo, useState } from "react";
import {
  BranchesOutlined,
  CheckCircleOutlined,
  ClusterOutlined,
  CloseCircleOutlined,
  NodeIndexOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { Alert, Button, Card, Checkbox, Col, Collapse, Flex, Form, InputNumber, Row, Space, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  getIssueDetectionJobs,
  getIssueDetectionStatus,
  runIssueDetectionStep,
  type IssueDetectionJob,
  type IssueDetectionRunResponse,
  type IssueDetectionStatus,
  type IssueDetectionStep,
  type PlatformName,
  type SocialPlatform,
} from "../../../lib/api";
import { platformLabel } from "../../../lib/app-helpers";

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
    step: "generate_issues",
    label: "Generate Issues",
    description: "Kirim cluster valid ke LLM dan assign anggota cluster.",
  },
  {
    step: "update_issue_lifecycle",
    label: "Update Lifecycle",
    description: "Pindahkan status issue berdasarkan last seen window.",
  },
];

function stepLabel(step: IssueDetectionStep) {
  if (step === "run_issue_detection_pipeline") {
    return "Run Pipeline";
  }
  return STEP_CONFIGS.find((item) => item.step === step)?.label || step;
}

export default function IssueDetectionPage({
  activePlatform,
  platforms,
}: IssueDetectionPageProps) {
  const [batchSize, setBatchSize] = useState(100);
  const [forceReprocess, setForceReprocess] = useState(false);
  const [runningStep, setRunningStep] = useState<IssueDetectionStep | null>(null);
  const [lastResponse, setLastResponse] = useState<IssueDetectionRunResponse | null>(null);
  const [status, setStatus] = useState<IssueDetectionStatus | null>(null);
  const [jobs, setJobs] = useState<IssueDetectionJob[]>([]);
  const [statusLoading, setStatusLoading] = useState(false);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedPlatformLabel = useMemo(
    () => platformLabel(activePlatform, platforms),
    [activePlatform, platforms],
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
      });
      setLastResponse(response);
      void refreshStatus();
      void refreshJobs();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Issue detection gagal dijalankan.");
    } finally {
      setRunningStep(null);
    }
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

  useEffect(() => {
    void refreshStatus();
    void refreshJobs();
  }, [activePlatform]);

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

      <Card className="panel-card" title="Pipeline Control" style={{ marginTop: 20 }}>
        <Flex vertical gap={16}>
          <Alert
            type="info"
            showIcon
            message="Gunakan Run Pipeline untuk menjalankan issue detection end-to-end."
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
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                loading={runningStep === "run_issue_detection_pipeline"}
                onClick={() => void handleRun("run_issue_detection_pipeline")}
              >
                Run Pipeline
              </Button>
            </Form.Item>
          </Form>

          {lastResponse ? (
            <Alert
              type="success"
              showIcon
              icon={<CheckCircleOutlined />}
              message={`${stepLabel(lastResponse.step)} masuk queue. Task ${lastResponse.task_id}.`}
            />
          ) : null}
          {error ? (
            <Alert type="error" showIcon icon={<CloseCircleOutlined />} message={error} />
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
    </div>
  );
}
