import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Col, Drawer, Empty, Flex, Modal, Row, Select, Skeleton, Space, Statistic, Tag, Typography } from "antd";
import { MessageOutlined } from "@ant-design/icons";
import cloud from "d3-cloud";

import type {
  SocialContentCommentAnalysis,
  SocialContentCommentAnalysisClusterPoint,
  SocialContentCommentClusterGroup,
  SocialContentCommentDistributionItem,
  SocialContentCommentWordCloudItem,
} from "../../../lib/api";
import { maskUsername } from "../../../lib/app-helpers";

const { Paragraph, Text } = Typography;
type CommentClusterColorMode = "cluster" | "sentiment" | "emotion";
type CommentWordCloudItem = {
  text: string;
  value: number;
  x: number;
  y: number;
  rotate: number;
  size: number;
  color: string;
};
type CommentWordCloudLayoutInput = {
  text: string;
  value: number;
  size: number;
  rotate: number;
  color: string;
  x?: number;
  y?: number;
};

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
const WORD_CLOUD_COLORS = [
  "var(--accent-ink)",
  "var(--accent)",
  "var(--danger)",
  "var(--warn)",
  "#14b8a6",
  "#a855f7",
  "#12b76a",
];
const WORD_CLOUD_MAX_WORDS = 40;
const WORD_CLOUD_MIN_FONT = 14;
const WORD_CLOUD_MAX_FONT = 52;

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

function CommentWordCloud({ items }: { items?: SocialContentCommentWordCloudItem[] }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cloudItems = items ?? [];
  const [containerWidth, setContainerWidth] = useState(640);
  const [layout, setLayout] = useState<CommentWordCloudItem[]>([]);
  const height = wordCloudHeight(containerWidth);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) {
      return;
    }

    function updateWidth() {
      setContainerWidth(Math.max(320, Math.round(element?.clientWidth || 640)));
    }

    updateWidth();
    if (typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver((entries) => {
      const nextWidth = entries[0]?.contentRect.width ?? element.clientWidth;
      setContainerWidth(Math.max(320, Math.round(nextWidth)));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const words = wordCloudInput(items ?? []);
    if (!words.length) {
      setLayout([]);
      return;
    }

    let cancelled = false;
    const layoutEngine = cloud<CommentWordCloudLayoutInput>()
      .size([containerWidth, height])
      .words(words)
      .padding(2)
      .rotate((word) => word.rotate)
      .font("Plus Jakarta Sans")
      .fontSize((word) => word.size)
      .spiral("archimedean")
      .random(seededRandom(wordCloudSeed(words)))
      .on("end", (placedWords) => {
        if (cancelled) {
          return;
        }
        setLayout(
          placedWords
            .filter((word) => typeof word.x === "number" && typeof word.y === "number")
            .map((word) => ({
              color: word.color,
              rotate: word.rotate,
              size: word.size,
              text: word.text,
              value: word.value,
              x: word.x ?? 0,
              y: word.y ?? 0,
            })),
        );
      });

    layoutEngine.start();
    return () => {
      cancelled = true;
      layoutEngine.stop();
    };
  }, [items, containerWidth, height]);

  if (!cloudItems.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada kata dominan." />;
  }

  return (
    <div className="comment-analysis-word-cloud" ref={containerRef}>
      {layout.length ? (
        <svg aria-label="Comment word cloud" role="img" viewBox={`0 0 ${containerWidth} ${height}`}>
          <g transform={`translate(${containerWidth / 2}, ${height / 2})`}>
            {layout.map((item) => (
              <text
                className="comment-analysis-word-cloud-token"
                dominantBaseline="middle"
                fill={item.color}
                fontSize={item.size}
                fontWeight={item.size >= 34 ? 900 : 760}
                key={item.text}
                textAnchor="middle"
                transform={`translate(${item.x}, ${item.y}) rotate(${item.rotate})`}
              >
                <title>{`${item.text}: ${item.value} mentions`}</title>
                {item.text}
              </text>
            ))}
          </g>
        </svg>
      ) : (
        <Skeleton active paragraph={{ rows: 3 }} />
      )}
    </div>
  );
}

function wordCloudInput(items: SocialContentCommentWordCloudItem[]): CommentWordCloudLayoutInput[] {
  const limitedItems = items.slice(0, WORD_CLOUD_MAX_WORDS);
  const counts = limitedItems.map((item) => item.count);
  const maxCount = Math.max(...counts, 1);
  const minCount = Math.min(...counts, maxCount);
  const range = Math.sqrt(maxCount) - Math.sqrt(minCount) || 1;

  return limitedItems.map((item, index) => {
    const normalized = (Math.sqrt(item.count) - Math.sqrt(minCount)) / range;
    return {
      color: WORD_CLOUD_COLORS[index % WORD_CLOUD_COLORS.length],
      rotate: index > 0 && index % 13 === 0 ? 8 : 0,
      size: Math.round(WORD_CLOUD_MIN_FONT + normalized * (WORD_CLOUD_MAX_FONT - WORD_CLOUD_MIN_FONT)),
      text: item.word,
      value: item.count,
    };
  });
}

function wordCloudHeight(width: number) {
  return Math.min(280, Math.max(210, Math.round(width * 0.38)));
}

function wordCloudSeed(words: CommentWordCloudLayoutInput[]) {
  return words.reduce((hash, word) => {
    let nextHash = hash;
    for (const character of word.text) {
      nextHash = (nextHash * 31 + character.charCodeAt(0)) >>> 0;
    }
    return (nextHash + word.value) >>> 0;
  }, 2166136261);
}

function seededRandom(seed: number) {
  let value = seed % 2147483647;
  if (value <= 0) {
    value += 2147483646;
  }
  return () => {
    value = (value * 16807) % 2147483647;
    return (value - 1) / 2147483646;
  };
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
  const [detailClusterLabel, setDetailClusterLabel] = useState<number | null>(null);
  const positivePercentage = analysis ? distributionValue(analysis.sentiment_distribution, "POSITIVE") : 0;
  const negativePercentage = analysis ? distributionValue(analysis.sentiment_distribution, "NEGATIVE") : 0;
  const neutralPercentage = analysis ? distributionValue(analysis.sentiment_distribution, "NEUTRAL") : 0;
  const points = clusterPoints(analysis?.clusters ?? []);
  const clusterGroups = analysis?.cluster_groups ?? [];
  const visibleClusterGroups = clusterGroups.slice(0, 3);
  const detailCluster = clusterGroups.find((group) => group.cluster_label === detailClusterLabel) ?? null;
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

  function openClusterDetail(clusterLabel: number) {
    setSelectedClusterLabel(clusterLabel);
    setDetailClusterLabel(clusterLabel);
  }

  function selectClusterFromPoint(clusterLabel: number) {
    setSelectedClusterLabel(clusterLabel);
    if (clusterLabel !== -1) {
      setDetailClusterLabel(clusterLabel);
    }
  }

  function closeDrawer() {
    setSelectedClusterLabel(null);
    setDetailClusterLabel(null);
    onClose();
  }

  return (
    <>
      <Drawer
        open={open}
        title={
          <Flex vertical gap={2}>
            <Text className="eyebrow-text">COMMENT ANALYSIS</Text>
            <Text strong>{sourceLabel}</Text>
          </Flex>
        }
        width="min(980px, 100vw)"
        onClose={closeDrawer}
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
              <Col xs={24}>
                <Card className="panel-card" title="Comment Word Cloud">
                  <CommentWordCloud items={analysis.word_cloud} />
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
                            <Text strong>{maskUsername(comment.username)}</Text>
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
                              <Button
                                size="small"
                                onClick={() => {
                                  setSelectedClusterLabel(null);
                                  setDetailClusterLabel(null);
                                }}
                              >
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
                              onClick={() => selectClusterFromPoint(point.cluster_label)}
                              onKeyDown={(event) => {
                                if (event.key === "Enter" || event.key === " ") {
                                  selectClusterFromPoint(point.cluster_label);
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
                              title={`${maskUsername(point.username)}: ${point.comment || "-"} | ${point.sentiment || "-"} | ${
                                point.emotion || "-"
                              } | ${point.like_count ?? 0} likes | ${clusterDisplayLabel(point.cluster_label)}`}
                            />
                          ))}
                        </div>
                        <ClusterGroups
                          groups={visibleClusterGroups}
                          totalGroupCount={clusterGroups.length}
                          selectedClusterLabel={selectedClusterLabel}
                          onSelectCluster={openClusterDetail}
                          onViewAllGroups={() => {
                            if (clusterGroups[0]) {
                              openClusterDetail(clusterGroups[0].cluster_label);
                            }
                          }}
                        />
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
      <ClusterDetailModal
        group={detailCluster}
        groups={clusterGroups}
        selectedClusterLabel={detailClusterLabel}
        onClose={() => setDetailClusterLabel(null)}
        onSelectCluster={openClusterDetail}
        onViewAll={onViewAllComments}
      />
    </>
  );
}

function ClusterGroups({
  groups,
  totalGroupCount,
  selectedClusterLabel,
  onSelectCluster,
  onViewAllGroups,
}: {
  groups: SocialContentCommentClusterGroup[];
  totalGroupCount: number;
  selectedClusterLabel: number | null;
  onSelectCluster: (clusterLabel: number) => void;
  onViewAllGroups: () => void;
}) {
  if (!groups.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada conversation group." />;
  }

  return (
    <Flex vertical gap={10}>
      <Flex justify="space-between" align="center" gap={12} wrap>
        <Text strong>Top Conversation Groups</Text>
        {totalGroupCount > 3 ? (
          <Button size="small" type="link" onClick={onViewAllGroups}>
            View all {totalGroupCount} groups
          </Button>
        ) : null}
      </Flex>
      {groups.map((group) => (
        <div
          className={`comment-analysis-cluster-group${
            selectedClusterLabel === group.cluster_label ? " is-selected" : ""
          }`}
          key={group.cluster_label}
          role="button"
          tabIndex={0}
          onClick={() => onSelectCluster(group.cluster_label)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              onSelectCluster(group.cluster_label);
            }
          }}
        >
          <Flex justify="space-between" align="start" gap={12} wrap>
            <Text strong>{group.name}</Text>
            <Text type="secondary">
              {group.comment_count} comments · {metricPercent(group.percentage)}%
            </Text>
          </Flex>
          <span className="comment-analysis-cluster-group-preview">
            {group.representative_comments[0]?.comment || "Representative comment belum tersedia."}
          </span>
          <Space size={4} wrap>
            {group.dominant_sentiment ? (
              <Tag color={sentimentTagColor(group.dominant_sentiment)}>
                {dominantPercentageText(group.dominant_sentiment, group.sentiment_distribution, group.comment_count)}
              </Tag>
            ) : null}
            {group.dominant_emotion ? <Tag>{group.dominant_emotion}</Tag> : null}
            <Tag color="processing">Open detail</Tag>
          </Space>
        </div>
      ))}
    </Flex>
  );
}

function ClusterDetailModal({
  group,
  groups,
  selectedClusterLabel,
  onClose,
  onSelectCluster,
  onViewAll,
}: {
  group: SocialContentCommentClusterGroup | null;
  groups: SocialContentCommentClusterGroup[];
  selectedClusterLabel: number | null;
  onClose: () => void;
  onSelectCluster: (clusterLabel: number) => void;
  onViewAll: (clusterLabel: number) => void;
}) {
  return (
    <Modal
      className="comment-analysis-cluster-modal"
      footer={null}
      open={Boolean(group)}
      title={
        <Flex vertical gap={2}>
          <Text className="eyebrow-text">CONVERSATION GROUP DETAIL</Text>
          <Text strong>{group?.name || "Cluster detail"}</Text>
        </Flex>
      }
      width="min(980px, 96vw)"
      onCancel={onClose}
    >
      {group ? (
        <div className="comment-analysis-cluster-modal-body">
          <aside className="comment-analysis-cluster-modal-nav">
            <Text className="eyebrow-text">GROUPS</Text>
            <Flex vertical gap={8} style={{ marginTop: 8 }}>
              {groups.map((item) => (
                <div
                  className={`comment-analysis-cluster-modal-nav-item${
                    selectedClusterLabel === item.cluster_label ? " is-selected" : ""
                  }`}
                  key={item.cluster_label}
                  role="button"
                  tabIndex={0}
                  onClick={() => onSelectCluster(item.cluster_label)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      onSelectCluster(item.cluster_label);
                    }
                  }}
                >
                  <Flex justify="space-between" align="center" gap={8}>
                    <Text strong>{item.name}</Text>
                    <Text type="secondary">{item.comment_count}</Text>
                  </Flex>
                  <Text type="secondary">
                    {item.dominant_sentiment || "-"} · {item.dominant_emotion || "-"}
                  </Text>
                </div>
              ))}
            </Flex>
          </aside>
          <section className="comment-analysis-cluster-modal-content">
            <ClusterDetail
              group={group}
              onViewAll={(clusterLabel) => {
                onClose();
                onViewAll(clusterLabel);
              }}
            />
          </section>
        </div>
      ) : null}
    </Modal>
  );
}

function ClusterDetail({
  group,
  onViewAll,
}: {
  group: SocialContentCommentClusterGroup;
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
              <Text strong>{maskUsername(comment.username)}</Text>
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
