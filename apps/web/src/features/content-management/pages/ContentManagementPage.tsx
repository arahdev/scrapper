import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CalendarOutlined,
  EyeOutlined,
  FileTextOutlined,
  HeartOutlined,
  LinkOutlined,
  MessageOutlined,
  ReloadOutlined,
  SearchOutlined,
  ShareAltOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Drawer,
  Flex,
  Form,
  Image,
  Input,
  Skeleton,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
  Row,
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
import { buildApiUrl } from "../../../lib/api/client";
import { formatDate, formatDateOnly, platformLabel } from "../../../lib/app-helpers";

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

function formatEventDate(value: string | null | undefined) {
  return formatDateOnly(value);
}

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

function issueAssignmentColor(status: string | null | undefined) {
  if (status === "ASSIGNED") {
    return "success";
  }
  if (status === "LOW_CONFIDENCE") {
    return "warning";
  }
  if (status === "FAILED") {
    return "error";
  }
  if (status === "PENDING") {
    return "processing";
  }
  return "default";
}

function formatNumber(value: number | null | undefined) {
  return value === null || value === undefined ? "-" : value.toLocaleString("id-ID");
}

function detailValue(value: string | number | null | undefined) {
  return value === null || value === undefined || value === "" ? "-" : value;
}

function isRemoteUrl(value: string) {
  return /^https?:\/\//i.test(value);
}

function contentMediaDisplayUrl(mediaUrl: string) {
  if (isRemoteUrl(mediaUrl)) {
    return mediaUrl;
  }
  return buildApiUrl(`/public/content-management/media?url=${encodeURIComponent(mediaUrl)}`);
}

function isVideoMedia(detail: SocialContentManagementDetail) {
  const mediaType = (detail.media_type || detail.content_type || "").toLowerCase();
  const mediaUrl = detail.media_url || "";
  const hasVideoExtension = /\.(mp4|webm|mov)(\?|$)/i.test(mediaUrl);
  return hasVideoExtension || (isRemoteUrl(mediaUrl) && mediaType.includes("video"));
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
        title: "Issue",
        key: "issue",
        width: 260,
        render: (_, row) => {
          if (row.issue_name) {
            return (
              <Space size={4} wrap>
                <Tag color="purple">{row.issue_name}</Tag>
                {row.issue_scope ? <Tag>{row.issue_scope}</Tag> : null}
              </Space>
            );
          }
          if (row.issue_assignment_status) {
            return <Tag color={issueAssignmentColor(row.issue_assignment_status)}>{row.issue_assignment_status}</Tag>;
          }
          return "-";
        },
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
        title={
          <Flex vertical gap={2}>
            <Text className="eyebrow-text">Content Detail</Text>
            <Text strong>{selectedDetail?.author_username || "Memuat konten"}</Text>
          </Flex>
        }
        width="min(760px, 100vw)"
        extra={
          selectedDetail ? (
            <Button
              icon={<LinkOutlined />}
              href={selectedDetail.content_url}
              target="_blank"
              rel="noreferrer"
            >
              Buka Post
            </Button>
          ) : null
        }
        onClose={() => setSelectedDetail(null)}
      >
        {isDetailLoading && !selectedDetail ? <Skeleton active paragraph={{ rows: 10 }} /> : null}
        {selectedDetail ? (
          <Flex vertical gap={16}>
            {selectedDetail.media_url ? (
              <Card className="panel-card" size="small" title="Media Preview">
                {isVideoMedia(selectedDetail) ? (
                  <video
                    controls
                    src={contentMediaDisplayUrl(selectedDetail.media_url)}
                    style={{ width: "100%" }}
                  />
                ) : (
                  <Image
                    width="100%"
                    src={contentMediaDisplayUrl(selectedDetail.media_url)}
                    alt={selectedDetail.caption || "Media preview"}
                  />
                )}
              </Card>
            ) : null}

            <Card className="panel-card" size="small">
              <Flex vertical gap={12}>
                <Flex align="center" justify="space-between" gap={12} wrap="wrap">
                  <Space size={8} wrap>
                    <Tag>{platformLabel(selectedDetail.platform, platforms)}</Tag>
                    <Tag color={statusColor(selectedDetail.enrichment_status)}>
                      {selectedDetail.enrichment_status}
                    </Tag>
                    {selectedDetail.should_enrich !== null ? (
                      <Tag color={selectedDetail.should_enrich ? "blue" : "default"}>
                        should_enrich={String(selectedDetail.should_enrich)}
                      </Tag>
                    ) : null}
                  </Space>
                  <Text type="secondary">
                    <CalendarOutlined /> {formatDate(selectedDetail.published_at)}
                  </Text>
                </Flex>

                <Paragraph style={{ marginBottom: 0, whiteSpace: "pre-wrap" }}>
                  {selectedDetail.caption || "-"}
                </Paragraph>
              </Flex>
            </Card>

            <Row gutter={[12, 12]}>
              <Col xs={24} sm={8}>
                <Card className="panel-card" size="small">
                  <Statistic
                    title="Likes"
                    value={selectedDetail.like_count ?? 0}
                    prefix={<HeartOutlined />}
                    formatter={() => formatNumber(selectedDetail.like_count)}
                  />
                </Card>
              </Col>
              <Col xs={24} sm={8}>
                <Card className="panel-card" size="small">
                  <Statistic
                    title="Comments"
                    value={selectedDetail.comment_count ?? 0}
                    prefix={<MessageOutlined />}
                    formatter={() => formatNumber(selectedDetail.comment_count)}
                  />
                </Card>
              </Col>
              <Col xs={24} sm={8}>
                <Card className="panel-card" size="small">
                  <Statistic
                    title="Shares"
                    value={selectedDetail.share_count ?? 0}
                    prefix={<ShareAltOutlined />}
                    formatter={() => formatNumber(selectedDetail.share_count)}
                  />
                </Card>
              </Col>
            </Row>

            <Descriptions bordered column={1} size="small" title="Klasifikasi AI">
              <Descriptions.Item label="Primary Topic">
                {selectedDetail.primary_topic ? <Tag color="blue">{selectedDetail.primary_topic}</Tag> : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="Subtopic">
                {selectedDetail.subtopic ? <Tag>{selectedDetail.subtopic}</Tag> : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="Skip Reason">
                {selectedDetail.skip_reason ? <Tag>{selectedDetail.skip_reason}</Tag> : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="Main Entity">
                {detailValue(selectedDetail.main_entity)}
              </Descriptions.Item>
              <Descriptions.Item label="Main Event">
                {detailValue(selectedDetail.main_event)}
              </Descriptions.Item>
              <Descriptions.Item label="Location">
                {detailValue(selectedDetail.location)}
              </Descriptions.Item>
              <Descriptions.Item label="Event Date">
                {formatEventDate(selectedDetail.event_date)}
              </Descriptions.Item>
              <Descriptions.Item label="Issue">
                {selectedDetail.issue_name ? (
                  <Space size={4} wrap>
                    <Tag color="purple">{selectedDetail.issue_name}</Tag>
                    {selectedDetail.issue_scope ? <Tag>{selectedDetail.issue_scope}</Tag> : null}
                    {selectedDetail.issue_status ? <Tag>{selectedDetail.issue_status}</Tag> : null}
                  </Space>
                ) : (
                  "-"
                )}
              </Descriptions.Item>
              <Descriptions.Item label="Issue Assignment">
                {selectedDetail.issue_assignment_status ? (
                  <Tag color={issueAssignmentColor(selectedDetail.issue_assignment_status)}>
                    {selectedDetail.issue_assignment_status}
                  </Tag>
                ) : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="Processed">
                {formatDate(selectedDetail.processed_at)}
              </Descriptions.Item>
            </Descriptions>

            <Descriptions bordered column={1} size="small" title="Metadata">
              <Descriptions.Item label="Author">
                {detailValue(selectedDetail.author_username)}
              </Descriptions.Item>
              <Descriptions.Item label="Content Type">
                {detailValue(selectedDetail.content_type)}
              </Descriptions.Item>
              <Descriptions.Item label="Media Type">
                {detailValue(selectedDetail.media_type)}
              </Descriptions.Item>
              <Descriptions.Item label="Media URL">
                {selectedDetail.media_url ? (
                  <a href={contentMediaDisplayUrl(selectedDetail.media_url)} target="_blank" rel="noreferrer">
                    {selectedDetail.media_url}
                  </a>
                ) : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="Model">
                {detailValue(selectedDetail.model_name)}
              </Descriptions.Item>
              <Descriptions.Item label="Provider">
                {detailValue(selectedDetail.model_provider)}
              </Descriptions.Item>
              <Descriptions.Item label="Prompt Version">
                {detailValue(selectedDetail.prompt_version)}
              </Descriptions.Item>
              <Descriptions.Item label="Token">
                Input {formatNumber(selectedDetail.input_token_count)} · Output {formatNumber(selectedDetail.output_token_count)}
              </Descriptions.Item>
              <Descriptions.Item label="Engagement Lainnya">
                Views {formatNumber(selectedDetail.view_count)} · Reposts {formatNumber(selectedDetail.repost_count)}
              </Descriptions.Item>
            </Descriptions>
          </Flex>
        ) : null}
      </Drawer>
    </div>
  );
}
