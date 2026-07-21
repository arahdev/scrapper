import { useCallback, useEffect, useMemo, useState } from "react";
import {
  EyeOutlined,
  FileTextOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Drawer,
  Flex,
  Form,
  Input,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType, TablePaginationConfig } from "antd/es/table";

import {
  getManagedSocialContentDetail,
  listManagedSocialContents,
  type PlatformName,
  type SocialContentEnrichmentStatus,
  type SocialContentManagementDetail,
  type SocialContentManagementItem,
  type SocialPlatform,
} from "../../../lib/api";
import { formatDate, platformLabel } from "../../../lib/app-helpers";

const { Paragraph, Text, Title } = Typography;

const SKIP_REASON_OPTIONS = [
  "COMMERCIAL",
  "LOW_INFORMATION",
  "SPAM_ENGAGEMENT",
  "PERSONAL_NON_PUBLIC",
  "OTHER",
];

const PRIMARY_TOPIC_OPTIONS = [
  "POLITICS_GOVERNMENT",
  "LAW_CRIME",
  "ECONOMY_BUSINESS",
  "FINANCE",
  "TECHNOLOGY_CYBER",
  "HEALTH",
  "EDUCATION",
  "ENVIRONMENT_DISASTER",
  "DEFENSE_CONFLICT",
  "SOCIAL_RELIGION",
  "LABOR_EMPLOYMENT",
  "INFRASTRUCTURE_TRANSPORT",
  "ENERGY_MINING",
  "AGRICULTURE_FOOD",
  "SPORTS",
  "ENTERTAINMENT_LIFESTYLE",
  "OTHER",
  "UNKNOWN",
];

const SUBTOPIC_OPTIONS = [
  "GENERAL",
  "ELECTION",
  "POLITICAL_PARTY",
  "POLITICAL_FIGURE",
  "GOVERNMENT_ADMINISTRATION",
  "PUBLIC_POLICY",
  "REGULATION",
  "PUBLIC_PROGRAM",
  "PUBLIC_SERVICE",
  "LEGAL_REGULATION",
  "COURT_TRIAL",
  "LEGAL_DECISION",
  "LAW_ENFORCEMENT",
  "CORRUPTION",
  "FRAUD_SCAM",
  "VIOLENT_CRIME",
  "CYBERCRIME",
  "ARTIFICIAL_INTELLIGENCE",
  "SOFTWARE_APPLICATION",
  "DIGITAL_PLATFORM",
  "CYBERSECURITY",
  "DATA_BREACH",
  "PUBLIC_HEALTH",
  "FOOD_PRICE",
  "FOOTBALL",
  "MEDIA_JOURNALISM",
  "INSUFFICIENT_CONTEXT",
  "UNREADABLE_TEXT",
  "UNKNOWN",
  "OTHER",
];

type FilterFormValues = {
  keyword?: string;
  published_from?: string;
  published_to?: string;
  should_enrich?: boolean;
  skip_reason?: string;
  primary_topic?: string;
  subtopic?: string;
};

export type ContentManagementPageProps = {
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
};

function statusColor(status: SocialContentEnrichmentStatus) {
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

function formatNumber(value: number | null | undefined) {
  return value === null || value === undefined ? "-" : value.toLocaleString("id-ID");
}

function prettyJson(value: unknown) {
  if (value === null || value === undefined) {
    return "-";
  }
  if (typeof value === "string") {
    return value;
  }
  return JSON.stringify(value, null, 2);
}

export default function ContentManagementPage({
  activePlatform,
  platforms,
}: ContentManagementPageProps) {
  const [form] = Form.useForm<FilterFormValues>();
  const [items, setItems] = useState<SocialContentManagementItem[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [totalItems, setTotalItems] = useState(0);
  const [filters, setFilters] = useState<FilterFormValues>({});
  const [selectedDetail, setSelectedDetail] = useState<SocialContentManagementDetail | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const optionFromValues = useCallback(
    (values: string[]) => values.map((value) => ({ label: value, value })),
    [],
  );

  const loadContents = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await listManagedSocialContents({
        platform: activePlatform,
        page,
        page_size: pageSize,
        ...filters,
      });
      setItems(response.items);
      setTotalItems(response.total_items);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil daftar konten.");
    } finally {
      setIsLoading(false);
    }
  }, [activePlatform, filters, page, pageSize]);

  useEffect(() => {
    void loadContents();
  }, [loadContents]);

  useEffect(() => {
    setPage(1);
    setSelectedDetail(null);
  }, [activePlatform]);

  async function openDetail(row: SocialContentManagementItem) {
    setIsDetailLoading(true);
    setError(null);
    try {
      setSelectedDetail(await getManagedSocialContentDetail(row.id, activePlatform));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil detail konten.");
    } finally {
      setIsDetailLoading(false);
    }
  }

  function handleFilterSubmit(values: FilterFormValues) {
    setPage(1);
    setFilters(values);
  }

  function handleResetFilters() {
    form.resetFields();
    setPage(1);
    setFilters({});
  }

  const columns: ColumnsType<SocialContentManagementItem> = useMemo(
    () => [
      {
        title: "Platform",
        dataIndex: "platform",
        key: "platform",
        width: 120,
        render: (value: PlatformName) => platformLabel(value, platforms),
      },
      {
        title: "Author",
        dataIndex: "author_username",
        key: "author_username",
        width: 160,
        render: (value: string | null) => value || "-",
      },
      {
        title: "Caption",
        dataIndex: "caption",
        key: "caption",
        ellipsis: true,
        render: (value: string | null) => value || "-",
      },
      {
        title: "Published",
        dataIndex: "published_at",
        key: "published_at",
        width: 180,
        render: (value: string | null) => formatDate(value),
      },
      {
        title: "Enrich",
        dataIndex: "should_enrich",
        key: "should_enrich",
        width: 110,
        render: (value: boolean | null) => {
          if (value === null) {
            return "-";
          }
          return <Tag color={value ? "blue" : "default"}>{value ? "true" : "false"}</Tag>;
        },
      },
      {
        title: "Skip",
        dataIndex: "skip_reason",
        key: "skip_reason",
        width: 180,
        render: (value: string | null) => value ? <Tag>{value}</Tag> : "-",
      },
      {
        title: "Topic",
        key: "topic",
        width: 280,
        render: (_, row) => (
          <Space size={4} wrap>
            {row.primary_topic ? <Tag color="blue">{row.primary_topic}</Tag> : null}
            {row.subtopic ? <Tag>{row.subtopic}</Tag> : null}
            {!row.primary_topic && !row.subtopic ? "-" : null}
          </Space>
        ),
      },
      {
        title: "Status",
        dataIndex: "enrichment_status",
        key: "enrichment_status",
        width: 130,
        render: (value: SocialContentEnrichmentStatus) => <Tag color={statusColor(value)}>{value}</Tag>,
      },
      {
        title: "",
        key: "action",
        fixed: "right",
        width: 72,
        render: (_, row) => (
          <Button
            type="text"
            icon={<EyeOutlined />}
            onClick={() => void openDetail(row)}
            aria-label="Lihat detail konten"
          />
        ),
      },
    ],
    [activePlatform, platforms],
  );

  return (
    <div className="page-section">
      <Flex justify="space-between" align="start" gap={16} wrap="wrap">
        <div>
          <Text className="eyebrow-text">Content Repository</Text>
          <Title level={2} style={{ marginBottom: 4 }}>
            Content Management
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {platformLabel(activePlatform, platforms)} social_contents dengan hasil klasifikasi AI
          </Paragraph>
        </div>
        <Button icon={<ReloadOutlined />} loading={isLoading} onClick={() => void loadContents()}>
          Refresh
        </Button>
      </Flex>

      <Card className="panel-card" style={{ marginTop: 16 }}>
        <Form form={form} layout="vertical" onFinish={handleFilterSubmit}>
          <Flex gap={12} wrap="wrap" align="end">
            <Form.Item label="Keyword Caption" name="keyword" style={{ minWidth: 260, flex: "1 1 260px" }}>
              <Input prefix={<SearchOutlined />} placeholder="Cari caption" allowClear />
            </Form.Item>
            <Form.Item label="Dari Tanggal" name="published_from" style={{ minWidth: 170 }}>
              <Input type="date" />
            </Form.Item>
            <Form.Item label="Sampai Tanggal" name="published_to" style={{ minWidth: 170 }}>
              <Input type="date" />
            </Form.Item>
            <Form.Item label="Should Enrich" name="should_enrich" style={{ minWidth: 160 }}>
              <Select
                allowClear
                options={[
                  { label: "true", value: true },
                  { label: "false", value: false },
                ]}
              />
            </Form.Item>
            <Form.Item label="Skip Reason" name="skip_reason" style={{ minWidth: 220 }}>
              <Select allowClear showSearch options={optionFromValues(SKIP_REASON_OPTIONS)} />
            </Form.Item>
            <Form.Item label="Primary Topic" name="primary_topic" style={{ minWidth: 240 }}>
              <Select allowClear showSearch options={optionFromValues(PRIMARY_TOPIC_OPTIONS)} />
            </Form.Item>
            <Form.Item label="Subtopic" name="subtopic" style={{ minWidth: 220 }}>
              <Select allowClear showSearch options={optionFromValues(SUBTOPIC_OPTIONS)} />
            </Form.Item>
            <Form.Item>
              <Space>
                <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                  Filter
                </Button>
                <Button onClick={handleResetFilters}>Reset</Button>
              </Space>
            </Form.Item>
          </Flex>
        </Form>
      </Card>

      {error ? <Alert type="error" showIcon message={error} style={{ marginTop: 16 }} /> : null}

      <Card
        className="panel-card"
        title={
          <Space>
            <FileTextOutlined />
            <span>Daftar Konten</span>
          </Space>
        }
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="id"
          loading={isLoading}
          columns={columns}
          dataSource={items}
          pagination={{
            current: page,
            pageSize,
            total: totalItems,
            showSizeChanger: true,
          }}
          onChange={(pagination: TablePaginationConfig) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 20);
          }}
          scroll={{ x: 1300 }}
        />
      </Card>

      <Drawer
        open={Boolean(selectedDetail) || isDetailLoading}
        title="Detail Konten"
        width={720}
        onClose={() => setSelectedDetail(null)}
      >
        {selectedDetail ? (
          <Flex vertical gap={20}>
            <Descriptions bordered column={1} size="small">
              <Descriptions.Item label="Platform">{platformLabel(selectedDetail.platform, platforms)}</Descriptions.Item>
              <Descriptions.Item label="Author">{selectedDetail.author_username || "-"}</Descriptions.Item>
              <Descriptions.Item label="Published">{formatDate(selectedDetail.published_at)}</Descriptions.Item>
              <Descriptions.Item label="URL">
                <a href={selectedDetail.content_url} target="_blank" rel="noreferrer">
                  {selectedDetail.content_url}
                </a>
              </Descriptions.Item>
              <Descriptions.Item label="Engagement">
                Likes {formatNumber(selectedDetail.like_count)} · Comments {formatNumber(selectedDetail.comment_count)} ·
                Shares {formatNumber(selectedDetail.share_count)} · Views {formatNumber(selectedDetail.view_count)} ·
                Reposts {formatNumber(selectedDetail.repost_count)}
              </Descriptions.Item>
              <Descriptions.Item label="Classification">
                <Space size={4} wrap>
                  <Tag color={statusColor(selectedDetail.enrichment_status)}>{selectedDetail.enrichment_status}</Tag>
                  {selectedDetail.should_enrich !== null ? (
                    <Tag color={selectedDetail.should_enrich ? "blue" : "default"}>
                      should_enrich={String(selectedDetail.should_enrich)}
                    </Tag>
                  ) : null}
                  {selectedDetail.skip_reason ? <Tag>{selectedDetail.skip_reason}</Tag> : null}
                  {selectedDetail.primary_topic ? <Tag color="blue">{selectedDetail.primary_topic}</Tag> : null}
                  {selectedDetail.subtopic ? <Tag>{selectedDetail.subtopic}</Tag> : null}
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="Model">{selectedDetail.model_name || "-"}</Descriptions.Item>
              <Descriptions.Item label="Provider">{selectedDetail.model_provider || "-"}</Descriptions.Item>
              <Descriptions.Item label="Prompt Version">{selectedDetail.prompt_version || "-"}</Descriptions.Item>
              <Descriptions.Item label="Processed">{formatDate(selectedDetail.processed_at)}</Descriptions.Item>
            </Descriptions>

            <Card className="panel-card" title="Caption">
              <Paragraph style={{ whiteSpace: "pre-wrap", marginBottom: 0 }}>
                {selectedDetail.caption || "-"}
              </Paragraph>
            </Card>

            <Card className="panel-card" title="Raw Response">
              <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>{selectedDetail.raw_response || "-"}</pre>
            </Card>

            <Card className="panel-card" title="Raw Data">
              <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>{prettyJson(selectedDetail.raw_data)}</pre>
            </Card>
          </Flex>
        ) : null}
      </Drawer>
    </div>
  );
}
