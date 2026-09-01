import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { Alert, Card, Col, Empty, Flex, List, Pagination, Row, Segmented, Skeleton, Space, Tag, Typography } from "antd";
import { CommentOutlined, FireOutlined, MessageOutlined, RiseOutlined } from "@ant-design/icons";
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

type TrendMode = "share" | "volume";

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
  const [trendMode, setTrendMode] = useState<TrendMode>("share");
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
    <div className="si-page-stack si-conversations-page">
      {error ? <Alert type="warning" showIcon message="Conversations belum bisa dimuat" description={error} /> : null}

      <SectionHeading
        title="Audience Overview"
        description="Only contents with at least one successfully analyzed comment are included."
      />
      <Row className="si-conversations-row" gutter={[14, 14]}>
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
          <SectionHeading title="Audience Highlights" description="Compact signals from analyzed audience conversations." />
          <Row className="si-conversations-row" gutter={[16, 16]}>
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

          <SectionHeading title="Audience Reaction" description="Sentiment and emotion distribution from analyzed comments only." />
          <Row className="si-conversations-row" gutter={[16, 16]}>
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
              <Card
                className="si-panel"
                title="Sentiment Trend"
                extra={
                  <Segmented
                    className="chart-segmented"
                    options={[
                      { label: "Share %", value: "share" },
                      { label: "Volume", value: "volume" },
                    ]}
                    value={trendMode}
                    onChange={(value) => setTrendMode(value as TrendMode)}
                  />
                }
              >
                <ReactECharts className="dashboard-chart" option={trendOption(data.sentiment_trend, trendMode)} />
                {!data.sentiment_trend.length ? (
                  <Typography.Text type="secondary">No timestamped sentiment data available for this filter.</Typography.Text>
                ) : null}
              </Card>
            </Col>
          </Row>

          <Card
            className="si-panel"
            title={
              <Flex className="si-conversation-list-title" justify="space-between" align="center" gap={12} wrap>
                <span>Conversation List</span>
                <Typography.Text type="secondary">{formatNumber(data.total_items)} contents</Typography.Text>
              </Flex>
            }
          >
            <Flex className="si-conversation-sort" align="center" gap={10} wrap>
              <Typography.Text type="secondary">Sort by:</Typography.Text>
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

function SectionHeading({ description, title }: { description: string; title: string }) {
  return (
    <div className="si-conversations-section-heading">
      <Typography.Title level={4}>{title}</Typography.Title>
      <Typography.Text type="secondary">{description}</Typography.Text>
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
  const openConversation = () => {
    if (item) {
      onOpenContent(item, "conversation");
    }
  };
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => handleCardActivation(event, openConversation);
  const value =
    mode === "comments"
      ? `${formatCompact(item?.analyzed_comments ?? 0)} analyzed`
      : mode === "negative"
        ? `${formatPercent(item?.sentiment_percentages.negative ?? 0)} negative`
        : `${formatNumber(item?.polarization_score ?? 0)} score`;
  return (
    <Card
      className={item ? "si-panel si-highlight-card clickable" : "si-panel si-highlight-card"}
      role={item ? "button" : undefined}
      tabIndex={item ? 0 : undefined}
      title={title}
      onClick={item ? openConversation : undefined}
      onKeyDown={item ? handleKeyDown : undefined}
    >
      {item ? (
        <Space direction="vertical" size={6} className="full-width">
          <Typography.Text className="si-highlight-source" strong>{item.source || "Unknown account"}</Typography.Text>
          <Typography.Paragraph className="si-highlight-preview" ellipsis={{ rows: 2 }}>
            {item.text_preview || "No caption available."}
          </Typography.Paragraph>
          <Flex className="si-highlight-meta" justify="space-between" align="center" gap={8}>
            <Typography.Text type="secondary">{formatDateTime(item.published_at)}</Typography.Text>
            <Typography.Text strong>{value}</Typography.Text>
          </Flex>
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
  const openConversation = () => {
    if (content) {
      onOpenContent(content, "conversation");
    }
  };
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => handleCardActivation(event, openConversation);
  return (
    <Card
      className={content ? "si-panel si-highlight-card clickable" : "si-panel si-highlight-card"}
      role={content ? "button" : undefined}
      tabIndex={content ? 0 : undefined}
      title="Fastest Sentiment Shift"
      onClick={content ? openConversation : undefined}
      onKeyDown={content ? handleKeyDown : undefined}
    >
      {shift.available ? (
        <Space direction="vertical" size={6} className="full-width">
          <Typography.Text className="si-highlight-source" strong>{shift.source || "Unknown account"}</Typography.Text>
          <Typography.Paragraph className="si-highlight-preview" ellipsis={{ rows: 2 }}>
            {shift.text_preview || "No caption available."}
          </Typography.Paragraph>
          <Flex className="si-highlight-meta" justify="space-between" align="center" gap={8}>
            <Typography.Text type="secondary">
              {formatPercent(shift.previous_negative_percentage ?? 0)} to {formatPercent(shift.current_negative_percentage ?? 0)}
            </Typography.Text>
            <Typography.Text strong>+{formatNumber(delta)} pts</Typography.Text>
          </Flex>
        </Space>
      ) : (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={shift.reason || "Shift data unavailable."} />
      )}
    </Card>
  );
}

function handleCardActivation(event: KeyboardEvent<HTMLDivElement>, callback: () => void) {
  if (event.key !== "Enter" && event.key !== " ") {
    return;
  }
  event.preventDefault();
  callback();
}

function ConversationCard({
  item,
  onOpenContent,
}: {
  item: ConversationListItem;
  onOpenContent: (content: ConversationListItem, tab?: "overview" | "conversation") => void;
}) {
  const openContent = () => onOpenContent(item, "conversation");
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "Enter" && event.key !== " ") {
      return;
    }
    event.preventDefault();
    openContent();
  };

  return (
    <List.Item>
      <Card
        className="si-conversation-card clickable full-width"
        role="button"
        tabIndex={0}
        onClick={openContent}
        onKeyDown={handleKeyDown}
      >
        <Flex justify="space-between" align="flex-start" gap={14} wrap>
          <Space direction="vertical" size={8} className="si-conversation-card-main">
            <Typography.Text type="secondary">
              {item.source || "Unknown account"} · {item.platform.toUpperCase()} · {timeAgo(item.published_at)}
            </Typography.Text>
            <Typography.Paragraph className="si-content-detail-caption" ellipsis={{ rows: 2 }}>
              {item.text_preview || "No caption available."}
            </Typography.Paragraph>
            <Flex gap={8} wrap>
              <Tag color="blue">{formatCompact(item.analyzed_comments)} analyzed comments</Tag>
              {item.dominant_emotion ? <Tag>{item.dominant_emotion}</Tag> : null}
              {item.polarization_level ? <Tag color={item.polarization_level === "HIGH" ? "volcano" : "gold"}>{item.polarization_level} POLARIZATION</Tag> : null}
            </Flex>
            <StackedSentimentBar percentages={item.sentiment_percentages} />
          </Space>
        </Flex>
      </Card>
    </List.Item>
  );
}

function StackedSentimentBar({
  percentages,
}: {
  percentages: ConversationListItem["sentiment_percentages"];
}) {
  const negative = Math.max(0, percentages.negative || 0);
  const positive = Math.max(0, percentages.positive || 0);
  const neutral = Math.max(0, percentages.neutral || 0);
  return (
    <div className="si-stacked-sentiment">
      <Flex className="si-stacked-sentiment-labels" gap={8} wrap>
        <Typography.Text>Negative {formatPercent(negative)}</Typography.Text>
        <Typography.Text>· Positive {formatPercent(positive)}</Typography.Text>
        <Typography.Text>· Neutral {formatPercent(neutral)}</Typography.Text>
      </Flex>
      <div className="si-stacked-sentiment-bar" aria-label={`Negative ${negative}%, Positive ${positive}%, Neutral ${neutral}%`}>
        <span className="negative" style={{ width: `${negative}%` }} />
        <span className="positive" style={{ width: `${positive}%` }} />
        <span className="neutral" style={{ width: `${neutral}%` }} />
      </div>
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
    tooltip: {
      formatter: (params: unknown) => {
        const first = Array.isArray(params) ? params[0] : params;
        const name = typeof first === "object" && first && "name" in first ? String(first.name) : "";
        const item = items.find((candidate) => candidate.label === name);
        return item ? `${item.label}<br/>${formatNumber(item.count)} comments (${formatPercent(item.percentage)})` : "";
      },
      trigger: "axis",
    },
    xAxis: { data: items.map((item) => item.label), type: "category" },
    yAxis: { type: "value" },
  };
}

function trendOption(items: ConversationListResponse["sentiment_trend"], mode: TrendMode) {
  const suffix = mode === "share" ? "%" : "";
  return {
    color: [SENTIMENT_COLORS.POSITIVE, SENTIMENT_COLORS.NEGATIVE, SENTIMENT_COLORS.NEUTRAL],
    grid: { bottom: 36, left: 42, right: 18, top: 44 },
    legend: { top: 4 },
    series: [
      {
        data: items.map((item) => (mode === "share" ? item.positive_percentage : item.positive)),
        name: "Positive",
        smooth: true,
        type: "line",
      },
      {
        data: items.map((item) => (mode === "share" ? item.negative_percentage : item.negative)),
        name: "Negative",
        smooth: true,
        type: "line",
      },
      {
        data: items.map((item) => (mode === "share" ? item.neutral_percentage : item.neutral)),
        name: "Neutral",
        smooth: true,
        type: "line",
      },
    ],
    tooltip: { trigger: "axis" },
    xAxis: { data: items.map((item) => item.date), type: "category" },
    yAxis: {
      axisLabel: { formatter: `{value}${suffix}` },
      max: mode === "share" ? 100 : undefined,
      type: "value",
    },
  };
}
