import { useState } from "react";
import { Alert, Button, Card, Col, Drawer, Empty, Flex, Row, Select, Skeleton, Space, Statistic, Tag, Typography } from "antd";
import { MessageOutlined } from "@ant-design/icons";

import type {
  SocialContentCommentAnalysis,
  SocialContentCommentAnalysisClusterPoint,
  SocialContentCommentClusterGroup,
  SocialContentCommentDistributionItem,
} from "../../../lib/api";

const { Paragraph, Text } = Typography;
type CommentClusterColorMode = "cluster" | "sentiment" | "emotion";

type CommentAnalysisDrawerProps = {
  open: boolean;
  loading: boolean;
  error: string | null;
  analysis: SocialContentCommentAnalysis | null;
  sourceLabel: string;
  onClose: () => void;
  onViewAllComments: (clusterLabel: number | null) => void;
};

const EMOTION_COLORS = ["blue", "green", "volcano", "gold", "cyan", "magenta", "purple", "geekblue"];
const CLUSTER_COLORS = ["#3d5afe", "#12b76a", "#f59e0b", "#ef4444", "#14b8a6", "#a855f7", "#06b6d4", "#f97316"];
const SENTIMENT_COLORS: Record<string, string> = {
  POSITIVE: "#12b76a",
  NEGATIVE: "#ef4444",
  NEUTRAL: "#7f89b0",
};

function sentimentTagColor(label: string) {
  if (label === "POSITIVE") {
    return "success";
  }
  if (label === "NEGATIVE") {
    return "error";
  }
  if (label === "NEUTRAL") {
    return "default";
  }
  return "processing";
}

function distributionValue(items: SocialContentCommentDistributionItem[], label: string) {
  return items.find((item) => item.label === label)?.percentage ?? 0;
}

function metricPercent(value: number) {
  return Number(value.toFixed(2));
}

function clusterPoints(points: SocialContentCommentAnalysisClusterPoint[]) {
  if (!points.length) {
    return [];
  }
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;

  return points.map((point) => ({
    ...point,
    left: `${((point.x - minX) / spanX) * 92 + 4}%`,
    top: `${100 - (((point.y - minY) / spanY) * 92 + 4)}%`,
  }));
}

function clusterDisplayLabel(label: number) {
  return label === -1 ? "Unclustered" : `Cluster ${label + 1}`;
}

function distributionRecordItems(distribution: Record<string, number>, denominator: number) {
  return Object.entries(distribution).map(([label, count]) => ({
    label,
    count,
    percentage: denominator ? (count / denominator) * 100 : 0,
  }));
}

function clusterPointClassName(pointLabel: number, selectedLabel: number | null) {
  if (selectedLabel === null) {
    return "comment-analysis-scatter-point";
  }
  return pointLabel === selectedLabel
    ? "comment-analysis-scatter-point is-selected"
    : "comment-analysis-scatter-point is-muted";
}

function pointColor(
  point: SocialContentCommentAnalysisClusterPoint,
  mode: CommentClusterColorMode,
  clusterColorByLabel: Map<number, string>,
  emotionColorByLabel: Map<string, string>,
) {
  if (mode === "sentiment") {
    return SENTIMENT_COLORS[point.sentiment || ""] || "#3d5afe";
  }
  if (mode === "emotion") {
    return emotionColorByLabel.get(point.emotion || "") || "#3d5afe";
  }
  return point.cluster_label === -1 ? "#a3aed0" : clusterColorByLabel.get(point.cluster_label) || "#3d5afe";
}

function DistributionBars({
  items,
  colorForLabel,
}: {
  items: SocialContentCommentDistributionItem[];
  colorForLabel: (label: string, index: number) => string;
}) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada data distribusi." />;
  }

  return (
    <Flex vertical gap={12}>
      {items.map((item, index) => (
        <div className="comment-analysis-bar-row" key={item.label}>
          <Flex justify="space-between" align="center" gap={12} wrap>
            <Tag color={colorForLabel(item.label, index)}>{item.label}</Tag>
            <Text strong>
              {item.count} ({metricPercent(item.percentage)}%)
            </Text>
          </Flex>
          <div className="comment-analysis-bar-track">
            <div className="comment-analysis-bar-fill" style={{ width: `${Math.min(item.percentage, 100)}%` }} />
          </div>
        </div>
      ))}
    </Flex>
  );
}

export default function CommentAnalysisDrawer({
  open,
  loading,
  error,
  analysis,
  sourceLabel,
  onClose,
  onViewAllComments,
}: CommentAnalysisDrawerProps) {
  const [clusterColorMode, setClusterColorMode] = useState<CommentClusterColorMode>("cluster");
  const [selectedClusterLabel, setSelectedClusterLabel] = useState<number | null>(null);
  const [showAllClusterGroups, setShowAllClusterGroups] = useState(false);
  const positivePercentage = analysis ? distributionValue(analysis.sentiment_distribution, "POSITIVE") : 0;
  const negativePercentage = analysis ? distributionValue(analysis.sentiment_distribution, "NEGATIVE") : 0;
  const neutralPercentage = analysis ? distributionValue(analysis.sentiment_distribution, "NEUTRAL") : 0;
  const points = clusterPoints(analysis?.clusters ?? []);
  const visibleClusterGroups = showAllClusterGroups ? analysis?.cluster_groups ?? [] : (analysis?.cluster_groups ?? []).slice(0, 3);
  const selectedCluster = (analysis?.cluster_groups ?? []).find((group) => group.cluster_label === selectedClusterLabel) ?? null;
  const clusterColorByLabel = new Map(
    Array.from(new Set(points.map((point) => point.cluster_label).filter((label) => label !== -1))).map((label, index) => [
      label,
      CLUSTER_COLORS[index % CLUSTER_COLORS.length],
    ]),
  );
  const emotionColorByLabel = new Map(
    Array.from(new Set(points.map((point) => point.emotion).filter((label): label is string => Boolean(label)))).map(
      (label, index) => [label, CLUSTER_COLORS[(index + 2) % CLUSTER_COLORS.length]],
    ),
  );

  return (
    <Drawer
      open={open}
      title={
        <Flex vertical gap={2}>
          <Text className="eyebrow-text">COMMENT ANALYSIS</Text>
          <Text strong>{sourceLabel}</Text>
        </Flex>
      }
      width="min(980px, 100vw)"
      onClose={onClose}
    >
      {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} /> : null}

      {loading ? (
        <Skeleton active paragraph={{ rows: 12 }} />
      ) : !analysis ? (
        <Empty description="Belum ada analisis komentar." />
      ) : (
        <Flex vertical gap={16}>
          <Row gutter={[12, 12]}>
            <Col xs={12} md={8} xl={4}>
              <Card className="panel-card comment-analysis-metric-card" size="small">
                <Statistic title="Total Comments" value={analysis.total_comments} />
              </Card>
            </Col>
            <Col xs={12} md={8} xl={5}>
              <Card className="panel-card comment-analysis-metric-card" size="small">
                <Statistic title="Positive %" value={metricPercent(positivePercentage)} suffix="%" />
              </Card>
            </Col>
            <Col xs={12} md={8} xl={5}>
              <Card className="panel-card comment-analysis-metric-card" size="small">
                <Statistic title="Negative %" value={metricPercent(negativePercentage)} suffix="%" />
              </Card>
            </Col>
            <Col xs={12} md={8} xl={5}>
              <Card className="panel-card comment-analysis-metric-card" size="small">
                <Statistic title="Neutral %" value={metricPercent(neutralPercentage)} suffix="%" />
              </Card>
            </Col>
            <Col xs={24} md={16} xl={5}>
              <Card className="panel-card comment-analysis-metric-card" size="small">
                <Statistic title="Dominant Emotion" value={analysis.dominant_emotion || "-"} />
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]}>
            <Col xs={24} lg={12}>
              <Card className="panel-card" title="Sentiment Distribution">
                <DistributionBars items={analysis.sentiment_distribution} colorForLabel={sentimentTagColor} />
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card className="panel-card" title="Emotion Distribution">
                <DistributionBars
                  items={analysis.emotion_distribution}
                  colorForLabel={(_, index) => EMOTION_COLORS[index % EMOTION_COLORS.length]}
                />
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]}>
            <Col xs={24} xl={analysis.comment_embeddings_available ? 12 : 24}>
              <Card
                className="panel-card"
                title="Top Comments"
                extra={
                  <Button type="link" icon={<MessageOutlined />} onClick={() => onViewAllComments(null)}>
                    View all comments
                  </Button>
                }
              >
                {analysis.top_comments.length ? (
                  <Flex vertical gap={12}>
                    {analysis.top_comments.map((comment) => (
                      <div className="comment-analysis-top-comment" key={comment.id}>
                        <Flex justify="space-between" align="start" gap={12} wrap>
                          <Text strong>{comment.username || "-"}</Text>
                          <Text type="secondary">{comment.like_count ?? 0} likes</Text>
                        </Flex>
                        <Paragraph ellipsis={{ rows: 2, expandable: true }} style={{ margin: "6px 0" }}>
                          {comment.comment_text || "-"}
                        </Paragraph>
                        <Space size={4} wrap>
                          {comment.sentiment ? <Tag color={sentimentTagColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
                          {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
                        </Space>
                      </div>
                    ))}
                  </Flex>
                ) : (
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada top comment." />
                )}
              </Card>
            </Col>
            {analysis.comment_embeddings_available ? (
              <Col xs={24} xl={12}>
                <Card className="panel-card" title="Comment Clusters">
                  {points.length ? (
                    <Flex vertical gap={12}>
                      <Flex justify="space-between" align="center" gap={12} wrap>
                        <Space size={4} wrap>
                          <Tag>{analysis.cluster_summary.cluster_count} clusters</Tag>
                          <Tag color="success">{analysis.cluster_summary.clustered_comments} clustered</Tag>
                          <Tag color="default">
                            {analysis.cluster_summary.unclustered_comments} unclustered ·{" "}
                            {metricPercent(analysis.cluster_summary.unclustered_percentage)}%
                          </Tag>
                        </Space>
                        <Space size={8}>
                          {selectedClusterLabel !== null ? (
                            <Button size="small" onClick={() => setSelectedClusterLabel(null)}>
                              Clear selection
                            </Button>
                          ) : null}
                          <Text type="secondary">Color by</Text>
                          <Select
                            aria-label="Color comments by"
                            value={clusterColorMode}
                            style={{ width: 150 }}
                            options={[
                              { label: "Cluster", value: "cluster" },
                              { label: "Sentiment", value: "sentiment" },
                              { label: "Emotion", value: "emotion" },
                            ]}
                            onChange={setClusterColorMode}
                          />
                        </Space>
                      </Flex>
                      <div className="comment-analysis-scatter">
                        {points.map((point) => (
                          <span
                            aria-label={`comment cluster point ${point.comment_id}`}
                            className={clusterPointClassName(point.cluster_label, selectedClusterLabel)}
                            key={point.comment_id}
                            role="button"
                            tabIndex={0}
                            onClick={() => setSelectedClusterLabel(point.cluster_label)}
                            onKeyDown={(event) => {
                              if (event.key === "Enter" || event.key === " ") {
                                setSelectedClusterLabel(point.cluster_label);
                              }
                            }}
                            style={{
                              backgroundColor: pointColor(
                                point,
                                clusterColorMode,
                                clusterColorByLabel,
                                emotionColorByLabel,
                              ),
                              left: point.left,
                              top: point.top,
                            }}
                            title={`${point.username || "-"}: ${point.comment || "-"} | ${point.sentiment || "-"} | ${
                              point.emotion || "-"
                            } | ${point.like_count ?? 0} likes | ${clusterDisplayLabel(point.cluster_label)}`}
                          />
                        ))}
                      </div>
                      <ClusterGroups
                        groups={visibleClusterGroups}
                        totalGroupCount={analysis.cluster_groups.length}
                        showAll={showAllClusterGroups}
                        selectedClusterLabel={selectedClusterLabel}
                        onSelectCluster={setSelectedClusterLabel}
                        onToggleShowAll={() => setShowAllClusterGroups((value) => !value)}
                      />
                      {selectedCluster ? (
                        <ClusterDetail group={selectedCluster} onClear={() => setSelectedClusterLabel(null)} onViewAll={onViewAllComments} />
                      ) : null}
                    </Flex>
                  ) : (
                    <Empty description="Comment clustering belum tersedia karena cluster data belum tersedia." />
                  )}
                </Card>
              </Col>
            ) : null}
          </Row>
        </Flex>
      )}
    </Drawer>
  );
}

function ClusterGroups({
  groups,
  totalGroupCount,
  showAll,
  selectedClusterLabel,
  onSelectCluster,
  onToggleShowAll,
}: {
  groups: SocialContentCommentClusterGroup[];
  totalGroupCount: number;
  showAll: boolean;
  selectedClusterLabel: number | null;
  onSelectCluster: (clusterLabel: number) => void;
  onToggleShowAll: () => void;
}) {
  if (!groups.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada conversation group." />;
  }

  return (
    <Flex vertical gap={10}>
      <Flex justify="space-between" align="center" gap={12} wrap>
        <Text strong>Top Conversation Groups</Text>
        {totalGroupCount > 3 ? (
          <Button size="small" type="link" onClick={onToggleShowAll}>
            {showAll ? "Show top 3" : "View all clusters"}
          </Button>
        ) : null}
      </Flex>
      {groups.map((group) => (
        <button
          className={`comment-analysis-cluster-group${
            selectedClusterLabel === group.cluster_label ? " is-selected" : ""
          }`}
          key={group.cluster_label}
          type="button"
          onClick={() => onSelectCluster(group.cluster_label)}
        >
          <Flex justify="space-between" align="start" gap={12} wrap>
            <Text strong>{group.name}</Text>
            <Text type="secondary">
              {group.comment_count} comments · {metricPercent(group.percentage)}%
            </Text>
          </Flex>
          <Space size={4} wrap>
            {group.dominant_sentiment ? (
              <Tag color={sentimentTagColor(group.dominant_sentiment)}>
                {dominantPercentageText(group.dominant_sentiment, group.sentiment_distribution, group.comment_count)}
              </Tag>
            ) : null}
            {group.dominant_emotion ? <Tag>{group.dominant_emotion}</Tag> : null}
          </Space>
        </button>
      ))}
    </Flex>
  );
}

function ClusterDetail({
  group,
  onClear,
  onViewAll,
}: {
  group: SocialContentCommentClusterGroup;
  onClear: () => void;
  onViewAll: (clusterLabel: number) => void;
}) {
  const sentimentItems = distributionRecordItems(group.sentiment_distribution, group.comment_count);
  const emotionItems = distributionRecordItems(group.emotion_distribution, group.comment_count);

  return (
    <div className="comment-analysis-cluster-detail">
      <Flex justify="space-between" align="start" gap={12} wrap>
        <div>
          <Text strong>{group.name}</Text>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {group.comment_count} comments
          </Paragraph>
        </div>
        <Space size={8} wrap>
          <Button size="small" onClick={onClear}>
            Clear selection
          </Button>
          <Button size="small" icon={<MessageOutlined />} onClick={() => onViewAll(group.cluster_label)}>
            View all {group.comment_count} comments
          </Button>
        </Space>
      </Flex>

      <Row gutter={[12, 12]} style={{ marginTop: 12 }}>
        <Col xs={24} md={12}>
          <Text className="eyebrow-text">Sentiment</Text>
          <DistributionBars items={sentimentItems} colorForLabel={sentimentTagColor} />
        </Col>
        <Col xs={24} md={12}>
          <Text className="eyebrow-text">Dominant Emotion</Text>
          <div style={{ margin: "4px 0 8px" }}>
            <Text strong>{group.dominant_emotion || "-"}</Text>
          </div>
          <DistributionBars
            items={emotionItems}
            colorForLabel={(_, index) => EMOTION_COLORS[index % EMOTION_COLORS.length]}
          />
        </Col>
      </Row>

      <Flex vertical gap={10} style={{ marginTop: 14 }}>
        <Text strong>Representative Comments</Text>
        {group.representative_comments.map((comment) => (
          <div className="comment-analysis-representative-comment" key={comment.comment_id}>
            <Flex justify="space-between" align="start" gap={12} wrap>
              <Text strong>{comment.username || "-"}</Text>
              <Text type="secondary">{comment.like_count ?? 0} likes</Text>
            </Flex>
            <Paragraph ellipsis={{ rows: 2, expandable: true }} style={{ margin: "6px 0" }}>
              {comment.comment || "-"}
            </Paragraph>
            <Space size={4} wrap>
              {comment.sentiment ? <Tag color={sentimentTagColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
              {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
            </Space>
          </div>
        ))}
      </Flex>
    </div>
  );
}

function dominantPercentageText(label: string, distribution: Record<string, number>, denominator: number) {
  const percentage = denominator ? ((distribution[label] || 0) / denominator) * 100 : 0;
  return `${metricPercent(percentage)}% ${label}`;
}
