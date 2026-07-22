import { useMemo, useState } from "react";
import {
  BranchesOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  NodeIndexOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { Alert, Button, Card, Checkbox, Collapse, Flex, Form, InputNumber, Space, Tag, Typography } from "antd";

import {
  runIssueDetectionStep,
  type IssueDetectionRunResponse,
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
  const [error, setError] = useState<string | null>(null);

  const selectedPlatformLabel = useMemo(
    () => platformLabel(activePlatform, platforms),
    [activePlatform, platforms],
  );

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
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Issue detection gagal dijalankan.");
    } finally {
      setRunningStep(null);
    }
  }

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
    </div>
  );
}
