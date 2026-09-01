import { useEffect, useState, type ReactNode } from "react";
import { Alert, Button, Card, Col, Empty, Flex, List, Pagination, Progress, Row, Segmented, Skeleton, Space, Tag, Typography } from "antd";
import { ArrowRightOutlined, CommentOutlined, FireOutlined, MessageOutlined, RiseOutlined } from "@ant-design/icons";
import ReactECharts from "echarts-for-react";

import { listConversations } from "@/lib/api/conversations";
import type { AnalyticsQuery } from "@/lib/api/analytics";
import type {
  ConversationDistributionItem,
  ConversationListItem,
  ConversationListResponse,
  ConversationSort,
} from "@/lib/api/types";

import { formatCompact, formatDateTime, formatNumber, formatPercent, timeAgo } from "../portalModel";

const SENTIMENT_COLORS: Record<string, string> = {
  POSITIVE: "#16a34a",
  NEGATIVE: "#dc2626",
  NEUTRAL: "#64748b",
};

const sortOptions: Array<{ label: string; value: ConversationSort }> = [
  { label: "Most Discussed", value: "most_discussed" },
  { label: "Most Negative", value: "most_negative" },
  { label: "Most Positive", value: "most_positive" },
  { label: "Most Polarized", value: "most_polarized" },
  { label: "Recent", value: "recent" },
];

export function ConversationsPage({
  onOpenContent,
  query,
}: {
  onOpenContent: (content: ConversationListItem, tab?: "overview" | "conversation") => void;
  query: AnalyticsQuery;
}) {
  const [data, setData] = useState<ConversationListResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<ConversationSort>("most_discussed");
  const pageSize = 12;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    listConversations(query, { page, pageSize, sort })
      .then((response) => {
        if (!cancelled) {
          setData(response);
        }
      })
      .catch((conversationError) => {
        if (!cancelled) {
          setError(conversationError instanceof Error ? conversationError.message : "Conversation intelligence gagal dimuat.");
          setData(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [page, query, sort]);

  const summary = data?.summary;

  return (
    <div className="si-page-stack">
      <Flex className="si-section-toolbar" justify="space-between" align="center" gap={16} wrap>
        <div>
          <Typography.Title level={3}>Conversations</Typography.Title>
          <Typography.Text type="secondary">
            Audience sentiment and emotion, based only on contents with successfully analyzed comments.
          </Typography.Text>
        </div>
        <Segmented
          className="chart-segmented"
          options={sortOptions}
          value={sort}
          onChange={(value) => {
            setPage(1);
            setSort(value as ConversationSort);
          }}
        />
      </Flex>

      {error ? <Alert type="warning" showIcon message="Conversations belum bisa dimuat" description={error} /> : null}

      <Row gutter={[14, 14]}>
        <Col xs={24} sm={12} xl={6}>
          <ConversationMetricCard icon={<CommentOutlined />} label="Comments Analyzed" value={formatCompact(summary?.comments_analyzed ?? 0)} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <ConversationMetricCard icon={<MessageOutlined />} label="Contents Analyzed" value={formatNumber(summary?.contents_analyzed ?? 0)} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <ConversationMetricCard icon={<FireOutlined />} label="Negative Sentiment" value={formatPercent(summary?.negative_sentiment_percentage ?? 0)} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <ConversationMetricCard icon={<RiseOutlined />} label="Dominant Emotion" value={summary?.dominant_emotion ?? "-"} />
        </Col>
      </Row>

      {loading && !data ? <Skeleton active paragraph={{ rows: 10 }} /> : null}

      {data ? (
        <>
          <Row gutter={[16, 16]}>
            <Col xs={24} xl={6}>
              <HighlightCard title="Most Discussed" item={data.highlights.most_discussed} mode="comments" onOpenContent={onOpenContent} />
            </Col>
            <Col xs={24} xl={6}>
              <HighlightCard title="Most Negative" item={data.highlights.most_negative} mode="negative" onOpenContent={onOpenContent} />
            </Col>
            <Col xs={24} xl={6}>
              <HighlightCard title="Most Polarized" item={data.highlights.most_polarized} mode="polarized" onOpenContent={onOpenContent} />
            </Col>
            <Col xs={24} xl={6}>
              <FastestShiftCard onOpenContent={onOpenContent} shift={data.highlights.fastest_sentiment_shift} />
            </Col>
          </Row>

          <Row gutter={[16, 16]}>
            <Col xs={24} lg={12}>
              <Card className="si-panel" title="Sentiment Overview">
                <ReactECharts className="dashboard-chart compact-chart" option={donutOption(data.sentiment_distribution, SENTIMENT_COLORS)} />
                <DistributionLegend items={data.sentiment_distribution} />
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card className="si-panel" title="Emotion Overview">
                <ReactECharts className="dashboard-chart compact-chart" option={barOption(data.emotion_distribution)} />
              </Card>
            </Col>
            <Col xs={24}>
              <Card className="si-panel" title="Sentiment Trend">
                <ReactECharts className="dashboard-chart" option={trendOption(data.sentiment_trend)} />
                {!data.sentiment_trend.length ? (
                  <Typography.Text type="secondary">No timestamped sentiment data available for this filter.</Typography.Text>
                ) : null}
              </Card>
            </Col>
          </Row>

          <Card
            className="si-panel"
            title="Conversation List"
            extra={<Typography.Text type="secondary">{formatNumber(data.total_items)} eligible contents</Typography.Text>}
          >
            <List
              className="si-conversation-list"
              dataSource={data.items}
              loading={loading}
              locale={{
                emptyText: (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description="No analyzed conversations available for the selected filters."
                  />
                ),
              }}
              renderItem={(item) => <ConversationCard item={item} onOpenContent={onOpenContent} />}
            />
            {data.total_pages > 1 ? (
              <Flex justify="flex-end" className="si-list-footer">
                <Pagination
                  current={data.page}
                  pageSize={data.page_size}
                  total={data.total_items}
                  showSizeChanger={false}
                  onChange={setPage}
                />
              </Flex>
            ) : null}
          </Card>
        </>
      ) : null}
    </div>
  );
}

function ConversationMetricCard({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return (
    <Card className="si-panel si-kpi-card">
      <Space align="start">
        <span className="si-kpi-icon">{icon}</span>
        <div>
          <Typography.Text type="secondary">{label}</Typography.Text>
          <Typography.Title level={3}>{value}</Typography.Title>
        </div>
      </Space>
    </Card>
  );
}

function HighlightCard({
  item,
  mode,
  onOpenContent,
  title,
}: {
  item: ConversationListItem | null;
  mode: "comments" | "negative" | "polarized";
  onOpenContent: (content: ConversationListItem, tab?: "overview" | "conversation") => void;
  title: string;
}) {
  const value =
    mode === "comments"
      ? `${formatCompact(item?.analyzed_comments ?? 0)} analyzed`
      : mode === "negative"
        ? `${formatPercent(item?.sentiment_percentages.negative ?? 0)} negative`
        : `${formatNumber(item?.polarization_score ?? 0)} score`;
  return (
    <Card className="si-panel si-highlight-card" title={title}>
      {item ? (
        <Space direction="vertical" size={10} className="full-width">
          <Typography.Text strong>{item.source || "Unknown account"}</Typography.Text>
          <Typography.Paragraph ellipsis={{ rows: 2 }}>{item.text_preview || "No caption available."}</Typography.Paragraph>
          <Typography.Text type="secondary">{formatDateTime(item.published_at)}</Typography.Text>
          <Typography.Title level={4}>{value}</Typography.Title>
          <Button type="link" onClick={() => onOpenContent(item, "conversation")}>
            View Analysis <ArrowRightOutlined />
          </Button>
        </Space>
      ) : (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Not enough analyzed comments yet." />
      )}
    </Card>
  );
}

function FastestShiftCard({
  onOpenContent,
  shift,
}: {
  onOpenContent: (content: ConversationListItem, tab?: "overview" | "conversation") => void;
  shift: ConversationListResponse["highlights"]["fastest_sentiment_shift"];
}) {
  const delta = shift.delta_points ?? 0;
  const content =
    shift.content_id && shift.platform
      ? ({
          content_id: shift.content_id,
          platform: shift.platform,
          source: shift.source ?? null,
          text_preview: shift.text_preview ?? null,
          published_at: null,
          content_url: null,
          analyzed_comments: 0,
          sentiment: { negative: 0, neutral: 0, positive: 0 },
          sentiment_percentages: { negative: 0, neutral: 0, positive: 0 },
          dominant_emotion: null,
          cluster_count: null,
          polarization_score: 0,
          polarization_level: null,
        } satisfies ConversationListItem)
      : null;
  return (
    <Card className="si-panel si-highlight-card" title="Fastest Sentiment Shift">
      {shift.available ? (
        <Space direction="vertical" size={10}>
          <Typography.Text strong>{shift.source || "Unknown account"}</Typography.Text>
          <Typography.Paragraph ellipsis={{ rows: 2 }}>{shift.text_preview || "No caption available."}</Typography.Paragraph>
          <Typography.Title level={4}>+{formatNumber(delta)} pts negative</Typography.Title>
          <Typography.Text type="secondary">
            {formatPercent(shift.previous_negative_percentage ?? 0)} to {formatPercent(shift.current_negative_percentage ?? 0)}
          </Typography.Text>
          {content ? (
            <Button type="link" onClick={() => onOpenContent(content, "conversation")}>
              View Analysis <ArrowRightOutlined />
            </Button>
          ) : null}
        </Space>
      ) : (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={shift.reason || "Shift data unavailable."} />
      )}
    </Card>
  );
}

function ConversationCard({
  item,
  onOpenContent,
}: {
  item: ConversationListItem;
  onOpenContent: (content: ConversationListItem, tab?: "overview" | "conversation") => void;
}) {
  return (
    <List.Item>
      <Card className="si-conversation-card full-width">
        <Flex justify="space-between" align="flex-start" gap={14} wrap>
          <Space direction="vertical" size={8}>
            <Typography.Text type="secondary">
              {item.source || "Unknown account"} · {item.platform.toUpperCase()} · {timeAgo(item.published_at)}
            </Typography.Text>
            <Typography.Paragraph className="si-content-detail-caption" ellipsis={{ rows: 2 }}>
              {item.text_preview || "No caption available."}
            </Typography.Paragraph>
            <Flex gap={8} wrap>
              <Tag color="blue">{formatCompact(item.analyzed_comments)} analyzed comments</Tag>
              {item.dominant_emotion ? <Tag>{item.dominant_emotion}</Tag> : null}
              {item.cluster_count !== null ? <Tag>{formatNumber(item.cluster_count)} Conversation Clusters</Tag> : null}
              {item.polarization_level ? <Tag color={item.polarization_level === "HIGH" ? "volcano" : "gold"}>{item.polarization_level} POLARIZATION</Tag> : null}
            </Flex>
          </Space>
          <Space>
            <Button onClick={() => onOpenContent(item, "conversation")}>View Analysis</Button>
            <Button type="primary" onClick={() => onOpenContent(item, "overview")}>View Content</Button>
          </Space>
        </Flex>
        <Row gutter={[10, 10]} className="si-conversation-sentiment">
          <Col xs={24} md={8}>
            <SentimentProgress label="Negative" percent={item.sentiment_percentages.negative} status="exception" />
          </Col>
          <Col xs={24} md={8}>
            <SentimentProgress label="Positive" percent={item.sentiment_percentages.positive} status="success" />
          </Col>
          <Col xs={24} md={8}>
            <SentimentProgress label="Neutral" percent={item.sentiment_percentages.neutral} />
          </Col>
        </Row>
      </Card>
    </List.Item>
  );
}

function SentimentProgress({
  label,
  percent,
  status,
}: {
  label: string;
  percent: number;
  status?: "success" | "exception";
}) {
  return (
    <div>
      <Flex justify="space-between">
        <Typography.Text>{label}</Typography.Text>
        <Typography.Text strong>{formatPercent(percent)}</Typography.Text>
      </Flex>
      <Progress percent={Math.round(percent)} showInfo={false} status={status} />
    </div>
  );
}

function DistributionLegend({ items }: { items: ConversationDistributionItem[] }) {
  return (
    <Flex gap={8} wrap>
      {items.map((item) => (
        <Tag key={item.label}>
          {item.label}: {formatNumber(item.count)} ({formatPercent(item.percentage)})
        </Tag>
      ))}
    </Flex>
  );
}

function donutOption(items: ConversationDistributionItem[], colors: Record<string, string>) {
  return {
    color: items.map((item) => colors[item.label] ?? "#2563eb"),
    series: [
      {
        data: items.map((item) => ({ name: item.label, value: item.count })),
        radius: ["48%", "72%"],
        type: "pie",
      },
    ],
    tooltip: { trigger: "item" },
  };
}

function barOption(items: ConversationDistributionItem[]) {
  return {
    grid: { bottom: 28, left: 36, right: 16, top: 20 },
    series: [{ data: items.map((item) => item.count), type: "bar" }],
    tooltip: { trigger: "axis" },
    xAxis: { data: items.map((item) => item.label), type: "category" },
    yAxis: { type: "value" },
  };
}

function trendOption(items: ConversationListResponse["sentiment_trend"]) {
  return {
    color: [SENTIMENT_COLORS.POSITIVE, SENTIMENT_COLORS.NEGATIVE, SENTIMENT_COLORS.NEUTRAL],
    grid: { bottom: 30, left: 36, right: 16, top: 22 },
    legend: { bottom: 0 },
    series: [
      { data: items.map((item) => item.positive), name: "Positive", smooth: true, type: "line" },
      { data: items.map((item) => item.negative), name: "Negative", smooth: true, type: "line" },
      { data: items.map((item) => item.neutral), name: "Neutral", smooth: true, type: "line" },
    ],
    tooltip: { trigger: "axis" },
    xAxis: { data: items.map((item) => item.date), type: "category" },
    yAxis: { type: "value" },
  };
}
