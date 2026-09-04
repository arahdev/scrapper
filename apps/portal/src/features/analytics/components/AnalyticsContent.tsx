import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type Dispatch,
  type KeyboardEvent,
  type ReactNode,
  type SetStateAction,
} from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Flex,
  Input,
  List,
  Pagination,
  Row,
  Segmented,
  Select,
  Skeleton,
  Space,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  ClockCircleOutlined,
  CommentOutlined,
  EnvironmentOutlined,
  EyeOutlined,
  FileTextOutlined,
  FireOutlined,
  GlobalOutlined,
  InfoCircleOutlined,
  LineChartOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import * as echarts from "echarts";
import ReactECharts from "echarts-for-react";
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip as LeafletTooltip, useMap } from "react-leaflet";

import { PortalDrawer, PortalModal } from "@/app/components/PortalOverlays";
import {
  contentMediaDisplayUrl,
  getManagedSocialContentCommentAnalysis,
  getManagedSocialContentCommentWordCloudSvg,
  getManagedSocialContentDetail,
  listManagedSocialContentComments,
  listManagedSocialContents,
} from "@/lib/api/content-management";
import {
  getAnalyticsEngagement,
  getAnalyticsSources,
  getPortalTopicDetail,
  getPortalTopics,
  type AnalyticsQuery,
} from "@/lib/api/analytics";
import {
  getGeoIntelligenceContents,
  getGeoIntelligencePoints,
  getGeoIntelligenceRegions,
  getGeoIntelligenceRegionIssues,
} from "@/lib/api/geo-intelligence";
import {
  getSocialIssueAudience,
  getSocialIssueCommentWordCloudSvg,
  getSocialIssueDetail,
  getSocialIssueGeographic,
  listSocialIssueAnalyzedComments,
  listSocialIssues,
} from "@/lib/api/issue-detection";
import { LEAFLET_TILE_ATTRIBUTION, LEAFLET_TILE_MAX_ZOOM, LEAFLET_TILE_SUBDOMAINS, LEAFLET_TILE_URL } from "@/lib/map-config";
import type {
  AnalyticsOverview,
  AnalyticsPoint,
  ConversationListItem,
  GeoContentsResponse,
  GeoRegionIssuesResponse,
  GeoPointItem,
  GeoRegionItem,
  GeoRegionLevel,
  HighEngagementContentItem,
  IssueQuickFilter,
  PlatformName,
  PortalContentCommentResponse,
  PortalIssueAudienceResponse,
  PortalIssueCommentsResponse,
  PortalIssueGeographicLocation,
  PortalIssueGeographicResponse,
  SocialContentManagementDetail,
  SocialContentManagementItem,
  SocialContentCommentAnalysis,
  SocialContentCommentAnalysisClusterPoint,
  SocialContentCommentClusterGroup,
  SocialContentCommentDistributionItem,
  SocialIssueContentItem,
  SocialIssueDetail,
  SocialIssueListItem,
  SourceAccountItem,
  PortalTopicDetailResponse,
  TopicMetricItem,
} from "@/lib/api/types";

import { lineOption } from "../charts/options";
import { type VolumeMetric, volumeMetricColors } from "../constants";
import { formatLabel } from "../formatters";
import type { usePortalIntelligence } from "../hooks/usePortalIntelligence";
import PortalGeoIntelligenceMap, { type GeoMapViewport } from "./PortalGeoIntelligenceMap";
import {
  buildIssueImportanceSummary,
  buildDateWindow,
  findKpi,
  formatCompact,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatTimeOnly,
  getIssueWarningSignal,
  growthUnavailableLabel,
  issueEntities,
  issueLocation,
  lifecycleLabel,
  lifecycleTone,
  newestIssueTimestamp,
  sectionFromPath,
  timeAgo,
} from "../portalModel";
import { ConversationsPage } from "./ConversationsPage";

type PortalData = ReturnType<typeof usePortalIntelligence>;
type OpenableContent =
  | HighEngagementContentItem
  | SocialContentManagementItem
  | SocialIssueContentItem
  | ConversationListItem
  | { id: number; platform: string };
type ContentDrawerTab = "overview" | "comments" | "conversation";
type IssueDrawerTab = "overview" | "audience" | "geographic";
type RegionInsightTab = "issues" | "contents";
type IssueTrendMode = "share" | "volume";
type CommentClusterColorMode = "cluster" | "sentiment" | "emotion";
type ActivityMetric = Extract<VolumeMetric, "contents" | "engagement">;
type ChartClickEvent = { dataIndex?: number };

const COMMENT_CLUSTER_COLORS = ["#2563eb", "#16a34a", "#f97316", "#dc2626", "#0891b2", "#9333ea", "#ca8a04", "#0d9488"];
const COMMENT_SENTIMENT_COLORS: Record<string, string> = {
  POSITIVE: "green",
  NEGATIVE: "red",
  NEUTRAL: "default",
};
const COMMENT_SCATTER_SENTIMENT_COLORS: Record<string, string> = {
  POSITIVE: "#16a34a",
  NEGATIVE: "#dc2626",
  NEUTRAL: "#64748b",
};
const COMMENT_SCATTER_EMOTION_COLORS: Record<string, string> = {
  ANGER: "#dc2626",
  DISGUST: "#7c3aed",
  FEAR: "#9333ea",
  JOY: "#f59e0b",
  LOVE: "#ec4899",
  NEUTRAL: "#64748b",
  SADNESS: "#2563eb",
  SURPRISE: "#0d9488",
};

export function AnalyticsContent({
  activePath,
  geoFocusRegion,
  geoRegionLevel,
  navigate,
  onGeoFocusRegionChange,
  onGeoRegionLevelChange,
  overview,
  portalData,
  query,
}: {
  activePath: string;
  geoFocusRegion: GeoRegionItem | null;
  geoRegionLevel: GeoRegionLevel;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onGeoFocusRegionChange: (region: GeoRegionItem | null) => void;
  onGeoRegionLevelChange: (level: GeoRegionLevel) => void;
  overview: AnalyticsOverview;
  portalData: PortalData;
  query: AnalyticsQuery;
}) {
  const [selectedIssue, setSelectedIssue] = useState<SocialIssueListItem | null>(null);
  const [issueTab, setIssueTab] = useState<IssueDrawerTab>("overview");
  const [selectedContent, setSelectedContent] = useState<{ id: number; platform: string; initialTab?: ContentDrawerTab } | null>(null);
  const [selectedRegion, setSelectedRegion] = useState<GeoRegionItem | null>(null);
  const [selectedSource, setSelectedSource] = useState<SourceAccountItem | null>(null);

  const section = sectionFromPath(activePath);
  const handleGeoRegionLevelChange = (level: GeoRegionLevel) => {
    setSelectedRegion(null);
    onGeoRegionLevelChange(level);
  };
  const openIssue = (issue: SocialIssueListItem, tab: IssueDrawerTab = "overview") => {
    setIssueTab(tab);
    setSelectedIssue(issue);
  };
  const openContent = (content: OpenableContent, tab: ContentDrawerTab = "overview") => {
    const id = "content_id" in content ? content.content_id : content.id;
    const platform = "platform" in content ? content.platform : portalData.platform;
    setSelectedContent({ id, platform, initialTab: tab });
  };

  return (
    <>
      {section === "overview" ? (
        <OverviewPage
          onOpenContent={openContent}
          onOpenIssue={openIssue}
          onOpenRegion={setSelectedRegion}
          onViewConversations={() => navigate("/portal/conversations")}
          onViewGeographic={() => navigate("/analytics/geographic")}
          onViewAllIssues={() => navigate("/analytics/issues")}
          onViewSource={setSelectedSource}
          overview={overview}
          portalData={portalData}
          query={query}
        />
      ) : null}

      {section === "issues" ? <IssuesPage onOpenIssue={openIssue} portalData={portalData} query={query} /> : null}

      {section === "conversations" ? <ConversationsPage onOpenContent={openContent} query={query} /> : null}

      {section === "geographic" ? (
        <GeographicPage
          geoFocusRegion={geoFocusRegion}
          geoRegionLevel={geoRegionLevel}
          onGeoFocusRegionChange={(region) => {
            setSelectedRegion(null);
            onGeoFocusRegionChange(region);
          }}
          onOpenContent={openContent}
          onOpenRegion={setSelectedRegion}
          onRegionLevelChange={handleGeoRegionLevelChange}
          portalData={portalData}
          query={query}
          selectedRegion={selectedRegion}
        />
      ) : null}

      <RegionInsightDrawer
        geoRegionLevel={section === "geographic" ? geoRegionLevel : "province"}
        onClose={() => setSelectedRegion(null)}
        onOpenContent={openContent}
        onOpenIssue={openIssue}
        open={Boolean(selectedRegion)}
        platform={portalData.platform}
        query={query}
        region={selectedRegion}
      />
      <SourceDetailDrawer
        onClose={() => setSelectedSource(null)}
        onOpenContent={openContent}
        open={Boolean(selectedSource)}
        query={query}
        source={selectedSource}
      />
      <IssueDrawer
        issue={selectedIssue}
        onClose={() => setSelectedIssue(null)}
        onOpenContent={openContent}
        open={Boolean(selectedIssue)}
        platform={portalData.platform}
        tab={issueTab}
        onTabChange={setIssueTab}
      />
      <ContentDrawer content={selectedContent} onClose={() => setSelectedContent(null)} />
    </>
  );
}

function OverviewPage({
  onOpenContent,
  onOpenIssue,
  onOpenRegion,
  onViewConversations,
  onViewGeographic,
  onViewSource,
  onViewAllIssues,
  overview,
  portalData,
  query,
}: {
  onOpenContent: (content: OpenableContent) => void;
  onOpenIssue: (issue: SocialIssueListItem, tab?: IssueDrawerTab) => void;
  onOpenRegion: (region: GeoRegionItem) => void;
  onViewConversations: () => void;
  onViewGeographic: () => void;
  onViewSource: (source: SourceAccountItem) => void;
  onViewAllIssues: () => void;
  overview: AnalyticsOverview;
  portalData: PortalData;
  query: AnalyticsQuery;
}) {
  const [selectedTopic, setSelectedTopic] = useState<TopicMetricItem | null>(null);
  const [topicList, setTopicList] = useState<{
    error: string | null;
    items: TopicMetricItem[];
    loading: boolean;
    open: boolean;
  }>({ error: null, items: [], loading: false, open: false });
  const [sourceList, setSourceList] = useState<{
    error: string | null;
    items: SourceAccountItem[];
    loading: boolean;
    open: boolean;
  }>({ error: null, items: [], loading: false, open: false });
  const [topContentList, setTopContentList] = useState<{
    items: HighEngagementContentItem[];
    mode: "engagement" | "comments";
    title: string;
  } | null>(null);
  const totalContent = findKpi(overview.kpis, "total_content");
  const activeIssues = portalData.issues.filter((issue) => issue.status === "ACTIVE").length;
  const freshness = newestIssueTimestamp(portalData.issues, overview.content_volume);
  const trendingIssues = overview.trending_issues?.length ? overview.trending_issues : portalData.issues.slice(0, 5);
  const topTopics = overview.top_topics?.length
    ? overview.top_topics
    : overview.topic_distribution.map((item) => ({
        count: item.value,
        growth_rate: null,
        name: item.label,
        previous_count: 0,
      }));
  const openTopicList = useCallback(() => {
    setTopicList({ error: null, items: topTopics, loading: true, open: true });
    getPortalTopics(query, 50)
      .then((response) => {
        setTopicList({ error: null, items: response.items, loading: false, open: true });
      })
      .catch((topicError) => {
        setTopicList({
          error: topicError instanceof Error ? topicError.message : "Top topics gagal dimuat.",
          items: topTopics,
          loading: false,
          open: true,
        });
      });
  }, [query, topTopics]);
  const openSourceList = useCallback(() => {
    setSourceList({ error: null, items: overview.top_sources, loading: true, open: true });
    getAnalyticsSources(query, { page: 1, pageSize: 50 })
      .then((response) => {
        setSourceList({ error: null, items: response.items, loading: false, open: true });
      })
      .catch((sourceError) => {
        setSourceList({
          error: sourceError instanceof Error ? sourceError.message : "Top sources gagal dimuat.",
          items: overview.top_sources,
          loading: false,
          open: true,
        });
      });
  }, [overview.top_sources, query]);

  return (
    <div className="si-page-stack">
      <Flex className="si-section-toolbar" justify="space-between" align="center" gap={16} wrap>
        <FreshnessIndicator label="Last updated" value={freshness} />
        <Typography.Text type="secondary">
          Default window follows the selected global date range.
        </Typography.Text>
      </Flex>

      <Row gutter={[14, 14]}>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard icon={<FileTextOutlined />} label="Contents Monitored" value={formatCompact(totalContent.value)} note={deltaText(totalContent)} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard icon={<FireOutlined />} label="Active Issues" value={formatNumber(activeIssues)} note={`${formatNumber(portalData.issues.length)} total detected issues`} />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard
            icon={<EyeOutlined />}
            label="High Engagement Content"
            value={formatCompact(portalData.contents.total_items)}
            note="Content list is loaded from existing content endpoint."
          />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard
            icon={<CommentOutlined />}
            label="Comments Analyzed"
            value={formatCompact(portalData.commentStats?.summary.processed ?? 0)}
            note="Fetched and enriched comments only."
            onClick={onViewConversations}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} className="si-dashboard-grid">
        <Col xs={24} xl={14}>
          <ConversationActivityCard overview={overview} query={query} />
        </Col>
        <Col xs={24} xl={10}>
          <Card className="si-panel" title="Top Topics">
            <TopicRankedBars items={topTopics} limit={5} onSelect={setSelectedTopic} />
            <Flex className="si-list-footer" justify="flex-end">
              <Button type="link" disabled={!topTopics.length} onClick={openTopicList}>
                View all <ArrowRightOutlined />
              </Button>
            </Flex>
          </Card>
        </Col>
        <Col xs={24}>
          <Card
            className="si-panel si-trending-panel"
            title={
              <Flex className="si-trending-title" align="center" gap={10} wrap>
                <span>Issue</span> 
              </Flex>
            }
          >
            <List
              className="si-issue-list"
              dataSource={trendingIssues.slice(0, 5)}
              locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No active issues found." /> }}
              renderItem={(issue, index) => (
                <TrendingIssueCard index={index + 1} issue={issue} onOpen={() => onOpenIssue(issue)} showSummary={false} />
              )}
            />
            <Flex className="si-trending-footer" justify="flex-end">
              <Button type="link" onClick={onViewAllIssues}>
                View all issues <ArrowRightOutlined />
              </Button>
            </Flex>
          </Card>
        </Col>
        <Col xs={24} xl={14}>
          <GeographicHotspotsPreview
            onOpenRegion={onOpenRegion}
            onViewGeographic={onViewGeographic}
            regions={portalData.geoRegions}
          />
        </Col>
        <Col xs={24} xl={10}>
          <Card
            className="si-panel si-source-panel"
            title="Top Sources"
            extra={<Typography.Text type="secondary">Most active sources in the selected period</Typography.Text>}
          >
            <TopSourcesRankedList items={overview.top_sources} limit={5} onSelect={onViewSource} />
            <Flex className="si-list-footer" justify="flex-end">
              <Button type="link" disabled={!overview.top_sources.length} onClick={openSourceList}>
                View all <ArrowRightOutlined />
              </Button>
            </Flex>
          </Card>
        </Col>
        <Col xs={24} xl={12}>
          <TopContentCard
            description="Top content by overall engagement"
            items={overview.high_engagement_contents?.items ?? portalData.contents.items}
            mode="engagement"
            onOpenContent={onOpenContent}
            onViewAll={() =>
              setTopContentList({
                items: overview.high_engagement_contents?.items ?? portalData.contents.items,
                mode: "engagement",
                title: "High Engagement Content",
              })
            }
            title="High Engagement Content"
          />
        </Col>
        <Col xs={24} xl={12}>
          <TopContentCard
            description="Top content by comment volume"
            items={overview.most_discussed_contents?.items ?? []}
            mode="comments"
            onOpenContent={onOpenContent}
            onViewAll={() =>
              setTopContentList({
                items: overview.most_discussed_contents?.items ?? [],
                mode: "comments",
                title: "Most Discussed Content",
              })
            }
            title="Most Discussed Content"
          />
        </Col>
      </Row>
      <TopicListDrawer
        data={topicList}
        onClose={() => setTopicList((current) => ({ ...current, open: false }))}
        onSelect={setSelectedTopic}
      />
      <SourceListDrawer
        data={sourceList}
        onClose={() => setSourceList((current) => ({ ...current, open: false }))}
        onSelect={onViewSource}
      />
      <TopContentListDrawer
        data={topContentList}
        onClose={() => setTopContentList(null)}
        onOpenContent={onOpenContent}
      />
      <TopicDetailDrawer
        onClose={() => setSelectedTopic(null)}
        onOpenContent={onOpenContent}
        onOpenIssue={onOpenIssue}
        open={Boolean(selectedTopic)}
        platform={portalData.platform}
        query={query}
        topic={selectedTopic}
      />
    </div>
  );
}

function ConversationActivityCard({ overview, query }: { overview: AnalyticsOverview; query: AnalyticsQuery }) {
  const [activityMetric, setActivityMetric] = useState<ActivityMetric>("contents");
  const [selectedActivityDate, setSelectedActivityDate] = useState<string | null>(null);
  const [hourlyPoints, setHourlyPoints] = useState<AnalyticsPoint[]>([]);
  const [hourlyLoading, setHourlyLoading] = useState(false);
  const [hourlyError, setHourlyError] = useState<string | null>(null);
  const dateWindow = useMemo(() => buildDateWindow(query), [query.dateRange]);
  const isTodayRange = Number(query.dateRange || 7) <= 1;
  const hourlyDate = isTodayRange ? dateWindow.dateTo : selectedActivityDate;
  const dateOptions = useMemo(() => buildActivityDateOptions(overview.content_volume), [overview.content_volume]);

  useEffect(() => {
    setSelectedActivityDate(null);
  }, [query.dateRange, query.entity, query.issueId, query.location, query.platform, query.search, query.topic]);

  useEffect(() => {
    if (!hourlyDate) {
      setHourlyPoints([]);
      setHourlyError(null);
      setHourlyLoading(false);
      return;
    }

    let cancelled = false;
    setHourlyLoading(true);
    setHourlyError(null);
    setHourlyPoints([]);

    getAnalyticsEngagement(query, { dateFrom: hourlyDate, dateTo: hourlyDate, granularity: "hour" })
      .then((response) => {
        if (!cancelled) {
          setHourlyPoints(response.items);
        }
      })
      .catch((requestError) => {
        if (!cancelled) {
          setHourlyError(requestError instanceof Error ? requestError.message : "Conversation activity gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setHourlyLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [hourlyDate, query]);

  const chartPoints = hourlyDate ? hourlyPoints : overview.content_volume;
  const chartLabels = hourlyDate ? hourlyPoints.map((point) => formatHourBucket(point.date)) : undefined;
  const chartEvents = useMemo<Record<string, (params: ChartClickEvent) => void> | undefined>(() => {
    if (hourlyDate || isTodayRange) {
      return undefined;
    }
    return {
      click: (params) => {
        const point = overview.content_volume[Number(params.dataIndex)];
        if (point) {
          setSelectedActivityDate(toDateKey(point.date));
        }
      },
    };
  }, [hourlyDate, isTodayRange, overview.content_volume]);
  const activityLabel = activityMetric === "contents" ? "Monitored contents" : "Engagement activity";
  const description = hourlyDate
    ? `${activityLabel} by hour on ${formatActivityDate(hourlyDate)}.`
    : activityMetric === "contents"
      ? "Monitored contents over time."
      : "Engagement activity over time.";

  return (
    <Card
      className="si-panel"
      title="Conversation Activity"
      extra={
        <Space size={8} wrap>
          {hourlyDate && !isTodayRange ? (
            <Button size="small" icon={<ArrowLeftOutlined />} onClick={() => setSelectedActivityDate(null)}>
              Back
            </Button>
          ) : null}
          {!isTodayRange ? (
            <Select<string>
              allowClear
              className="si-activity-date-select"
              options={dateOptions}
              placeholder="Select date"
              size="small"
              value={selectedActivityDate ?? undefined}
              onChange={(value) => setSelectedActivityDate(value ?? null)}
            />
          ) : null}
          <Segmented
            className="chart-segmented"
            options={[
              { label: "Contents", value: "contents" },
              { label: "Engagement", value: "engagement" },
            ]}
            value={activityMetric}
            onChange={(value) => setActivityMetric(value as ActivityMetric)}
          />
        </Space>
      }
    >
      {hourlyError ? <Alert className="si-inline-alert" message={hourlyError} type="warning" showIcon /> : null}
      <ReactECharts
        className="dashboard-chart"
        onEvents={chartEvents ?? {}}
        option={lineOption(chartPoints, activityMetric, volumeMetricColors[activityMetric], {
          seriesName: activityLabel,
          xAxisLabels: chartLabels,
        })}
        showLoading={hourlyLoading}
      />
      <Typography.Text type="secondary">{description}</Typography.Text>
    </Card>
  );
}

function buildActivityDateOptions(points: AnalyticsPoint[]) {
  const seen = new Set<string>();
  return points
    .map((point) => toDateKey(point.date))
    .filter((value) => {
      if (seen.has(value)) {
        return false;
      }
      seen.add(value);
      return true;
    })
    .map((value) => ({ value, label: formatActivityDate(value) }));
}

function toDateKey(value: string) {
  const directDate = value.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  if (directDate) {
    return directDate;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function formatActivityDate(value: string) {
  return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short", year: "numeric" }).format(localDateFromKey(value));
}

function formatHourBucket(value: string) {
  const directHour = value.match(/T(\d{2})/)?.[1];
  if (directHour) {
    return `${directHour}:00`;
  }
  return new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function localDateFromKey(value: string) {
  const directDate = value.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (directDate) {
    return new Date(Number(directDate[1]), Number(directDate[2]) - 1, Number(directDate[3]));
  }
  return new Date(value);
}

function GeographicHotspotsPreview({
  onOpenRegion,
  onViewGeographic,
  regions,
}: {
  onOpenRegion: (region: GeoRegionItem) => void;
  onViewGeographic: () => void;
  regions: GeoRegionItem[];
}) {
  const sortedRegions = useMemo(
    () => [...regions].sort((a, b) => b.content_count - a.content_count || b.issue_count - a.issue_count),
    [regions],
  );
  const topHotspots = sortedRegions.slice(0, 3);
  const mapRegions = sortedRegions.slice(0, 12);

  return (
    <Card
      className="si-panel si-geo-hotspots-panel"
      title={
        <div className="si-card-title-stack">
          <span>Geographic Hotspots</span>
          <Typography.Text type="secondary">Where monitored activity is concentrated</Typography.Text>
        </div>
      }
      extra={
        <Button type="link" onClick={onViewGeographic}>
          View geographic <ArrowRightOutlined />
        </Button>
      }
    >
      <div className="si-geo-hotspots-layout">
        <div className="si-geo-hotspots-map">
          <GeoBoundaryMap regions={mapRegions} onRegionSelect={onOpenRegion} compact />
        </div>
        <div className="si-geo-hotspots-summary">
          <Typography.Text className="si-geo-hotspots-heading">Top Hotspots</Typography.Text>
          <List
            className="si-geo-hotspot-list"
            dataSource={topHotspots}
            locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No geographic data available." /> }}
            renderItem={(region, index) => {
              const growthPercent =
                region.growth?.available && typeof region.growth.growth_percent === "number"
                  ? region.growth.growth_percent
                  : null;
              return (
                <List.Item className="si-geo-hotspot-item">
                  <button className="si-geo-hotspot-row" type="button" onClick={() => onOpenRegion(region)}>
                    <span className="si-geo-hotspot-rank">#{index + 1}</span>
                    <span className="si-geo-hotspot-main">
                      <span>{region.region_name}</span>
                      <small>
                        {formatCompact(region.content_count)} contents · {formatNumber(region.issue_count)} issues
                      </small>
                    </span>
                    <GrowthPill value={growthPercent} />
                  </button>
                </List.Item>
              );
            }}
          />
        </div>
      </div>
      <ScopeNote />
    </Card>
  );
}

function TopicRankedBars({
  items,
  limit,
  onSelect,
}: {
  items: TopicMetricItem[];
  limit?: number;
  onSelect?: (item: TopicMetricItem) => void;
}) {
  const maxCount = Math.max(...items.map((item) => item.count), 1);
  const displayItems = typeof limit === "number" ? items.slice(0, limit) : items;

  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No topic data available." />;
  }

  return (
    <div className="si-topic-bars">
      {displayItems.map((item) => {
        const row = (
          <>
            <span className="si-topic-bar-main">
              <span className="si-topic-bar-label">{item.name}</span>
              <span className="si-topic-bar-track">
                <span className="si-topic-bar-fill" style={{ width: `${Math.max(6, (item.count / maxCount) * 100)}%` }} />
              </span>
            </span>
            <span className="si-topic-bar-metrics">
              <strong>{formatCompact(item.count)}</strong>
              <GrowthPill value={item.growth_rate} />
            </span>
          </>
        );

        return onSelect ? (
          <button key={item.name} className="si-topic-bar-row" type="button" onClick={() => onSelect(item)}>
            {row}
          </button>
        ) : (
          <div key={item.name} className="si-topic-bar-row static">
            {row}
          </div>
        );
      })}
    </div>
  );
}

function TopSourcesRankedList({
  items,
  limit,
  onSelect,
}: {
  items: SourceAccountItem[];
  limit?: number;
  onSelect: (source: SourceAccountItem) => void;
}) {
  const maxContent = Math.max(...items.map((item) => item.content), 1);
  const displayItems = typeof limit === "number" ? items.slice(0, limit) : items;

  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No source data available." />;
  }

  return (
    <div className="si-source-bars">
      {displayItems.map((item) => {
        const sourceLabel = formatSourceLabel(item.account);
        const platformLabel = item.platform ? item.platform.toUpperCase() : "UNKNOWN PLATFORM";

        return (
          <button
            key={`${item.platform || "unknown"}:${item.account}`}
            className="si-source-bar-row"
            type="button"
            onClick={() => onSelect(item)}
            aria-label={`Open ${sourceLabel} source analytics`}
          >
            <span className="si-source-name">
              <strong>{sourceLabel}</strong>
              <span>{platformLabel}</span>
            </span>
            <span className="si-source-bar-track" aria-hidden="true">
              <span className="si-source-bar-fill" style={{ width: `${Math.max(7, (item.content / maxContent) * 100)}%` }} />
            </span>
            <span className="si-source-count">{formatCompact(item.content)}</span>
          </button>
        );
      })}
    </div>
  );
}

function TopicListDrawer({
  data,
  onClose,
  onSelect,
}: {
  data: { error: string | null; items: TopicMetricItem[]; loading: boolean; open: boolean };
  onClose: () => void;
  onSelect: (topic: TopicMetricItem) => void;
}) {
  return (
    <PortalDrawer className="si-drawer" width={560} title="Top Topics" open={data.open} onClose={onClose} destroyOnClose>
      <Space direction="vertical" size={14} className="full-width">
        {data.error ? <Alert type="warning" showIcon message={data.error} /> : null}
        {data.loading ? <Skeleton active paragraph={{ rows: 4 }} /> : null}
        {data.items.length || !data.loading ? <TopicRankedBars items={data.items} onSelect={onSelect} /> : null}
      </Space>
    </PortalDrawer>
  );
}

function SourceListDrawer({
  data,
  onClose,
  onSelect,
}: {
  data: { error: string | null; items: SourceAccountItem[]; loading: boolean; open: boolean };
  onClose: () => void;
  onSelect: (source: SourceAccountItem) => void;
}) {
  return (
    <PortalDrawer className="si-drawer" width={560} title="Top Sources" open={data.open} onClose={onClose} destroyOnClose>
      <Space direction="vertical" size={14} className="full-width">
        {data.error ? <Alert type="warning" showIcon message={data.error} /> : null}
        {data.loading ? <Skeleton active paragraph={{ rows: 4 }} /> : null}
        {data.items.length || !data.loading ? <TopSourcesRankedList items={data.items} onSelect={onSelect} /> : null}
      </Space>
    </PortalDrawer>
  );
}

function formatSourceLabel(account: string) {
  const cleaned = account.trim();
  if (!cleaned || cleaned.toLowerCase() === "tidak diketahui") {
    return "Unknown source";
  }
  return cleaned.startsWith("@") ? cleaned : `@${cleaned}`;
}

function TopContentCard({
  description,
  items,
  mode,
  onOpenContent,
  onViewAll,
  title,
}: {
  description: string;
  items: HighEngagementContentItem[];
  mode: "engagement" | "comments";
  onOpenContent: (content: HighEngagementContentItem) => void;
  onViewAll: () => void;
  title: string;
}) {
  const previewItems = items.slice(0, 3);

  return (
    <Card
      className="si-panel si-top-content-card"
      title={
        <div className="si-card-title-stack">
          <span>{title}</span>
          <Typography.Text type="secondary">{description}</Typography.Text>
        </div>
      }
    >
      <List
        className="si-top-content-list"
        dataSource={previewItems}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No content available." /> }}
        renderItem={(content, index) => (
          <List.Item className="si-top-content-item">
            <button className="si-top-content-row" type="button" onClick={() => onOpenContent(content)}>
              <span className="si-top-content-rank">#{index + 1}</span>
              <span className="si-top-content-main">
                <span className="si-top-content-caption">{content.caption || "No caption available."}</span>
                <small>
                  {formatSourceLabel(content.author_username || "")} · {content.platform.toUpperCase()}
                </small>
                <span className="si-top-content-primary">{topContentPrimaryMetric(content, mode)}</span>
                {topContentSecondaryMetric(content, mode) ? (
                  <span className="si-top-content-metrics">{topContentSecondaryMetric(content, mode)}</span>
                ) : null}
                {content.audience_reaction_available ? <Tag color="blue">Audience reaction available</Tag> : null}
              </span>
              <ArrowRightOutlined />
            </button>
          </List.Item>
        )}
      />
      <Flex className="si-top-content-footer" justify="flex-end">
        <Button type="link" disabled={!items.length} onClick={onViewAll}>
          View all <ArrowRightOutlined />
        </Button>
      </Flex>
    </Card>
  );
}

function TopContentListDrawer({
  data,
  onClose,
  onOpenContent,
}: {
  data: { items: HighEngagementContentItem[]; mode: "engagement" | "comments"; title: string } | null;
  onClose: () => void;
  onOpenContent: (content: HighEngagementContentItem) => void;
}) {
  return (
    <PortalDrawer className="si-drawer" width={560} title={data?.title || "Top Content"} open={Boolean(data)} onClose={onClose} destroyOnClose>
      <List
        className="si-top-content-list"
        dataSource={data?.items ?? []}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No content available." /> }}
        renderItem={(content, index) => (
          <List.Item className="si-top-content-item">
            <button className="si-top-content-row" type="button" onClick={() => onOpenContent(content)}>
              <span className="si-top-content-rank">#{index + 1}</span>
              <span className="si-top-content-main">
                <span className="si-top-content-caption">{content.caption || "No caption available."}</span>
                <small>
                  {formatSourceLabel(content.author_username || "")} · {content.platform.toUpperCase()}
                </small>
                <span className="si-top-content-primary">{topContentPrimaryMetric(content, data?.mode ?? "engagement")}</span>
                {topContentSecondaryMetric(content, data?.mode ?? "engagement") ? (
                  <span className="si-top-content-metrics">{topContentSecondaryMetric(content, data?.mode ?? "engagement")}</span>
                ) : null}
                {content.audience_reaction_available ? <Tag color="blue">Audience reaction available</Tag> : null}
              </span>
              <ArrowRightOutlined />
            </button>
          </List.Item>
        )}
      />
    </PortalDrawer>
  );
}

function topContentPrimaryMetric(content: HighEngagementContentItem, mode: "engagement" | "comments") {
  if (mode === "comments") {
    return content.comment_count === null || content.comment_count === undefined
      ? "Comments unavailable"
      : `${formatCompact(content.comment_count)} comments`;
  }
  return content.engagement_score === null || content.engagement_score === undefined
    ? "Engagement unavailable"
    : `${formatCompact(content.engagement_score)} engagement`;
}

function topContentSecondaryMetric(content: HighEngagementContentItem, mode: "engagement" | "comments") {
  const metrics = [
    mode === "comments" ? null : usefulMetric(content.comment_count, "comments"),
    usefulMetric(content.like_count, "likes"),
    usefulMetric(content.share_count, "shares"),
    usefulMetric(content.view_count, "views"),
  ];

  if (mode === "comments") {
    return metrics.filter(Boolean).join(" · ");
  }

  return metrics.filter(Boolean).join(" · ");
}

function usefulMetric(value: number | null | undefined, label: string) {
  return value === null || value === undefined ? null : `${formatCompact(value)} ${label}`;
}

function SourceDetailDrawer({
  onClose,
  onOpenContent,
  open,
  query,
  source,
}: {
  onClose: () => void;
  onOpenContent: (content: SocialContentManagementItem) => void;
  open: boolean;
  query: AnalyticsQuery;
  source: SourceAccountItem | null;
}) {
  const [contents, setContents] = useState<SocialContentManagementItem[]>([]);
  const [totalItems, setTotalItems] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dateWindow = useMemo(() => buildDateWindow(query), [query.dateRange]);

  useEffect(() => {
    if (!open || !source) {
      setContents([]);
      setTotalItems(0);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    listManagedSocialContents({
      author_username: source.account,
      location: query.location || null,
      main_entity: query.entity || null,
      page: 1,
      page_size: 6,
      platform: source.platform || query.platform || "instagram",
      primary_topic: query.topic || null,
      published_from: dateWindow.dateFrom,
      published_to: dateWindow.dateTo,
    })
      .then((response) => {
        if (!cancelled) {
          setContents(response.items);
          setTotalItems(response.total_items);
        }
      })
      .catch((sourceError) => {
        if (!cancelled) {
          setError(sourceError instanceof Error ? sourceError.message : "Detail source gagal dimuat.");
          setContents([]);
          setTotalItems(0);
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
  }, [dateWindow.dateFrom, dateWindow.dateTo, open, query.entity, query.location, query.platform, query.topic, source]);

  const sourceLabel = source ? formatSourceLabel(source.account) : "";
  const relatedIssues = uniqueSourceIssues(contents);

  return (
    <PortalDrawer className="si-drawer" width={560} title="Source Detail" open={open} onClose={onClose} destroyOnClose>
      {source ? (
        <Space direction="vertical" size={16} className="full-width">
          <div className="si-drawer-hero">
            <Typography.Text className="platform">{source.platform || "UNKNOWN PLATFORM"}</Typography.Text>
            <Typography.Title level={2}>{sourceLabel}</Typography.Title>
            <Flex gap={10} wrap>
              <MetricBlock label="Contents" value={formatCompact(source.content)} />
              <MetricBlock label="Relevant" value={formatCompact(source.relevant)} />
              <MetricBlock label="Engagement" value={formatCompact(source.engagement)} />
            </Flex>
          </div>

          {error ? <Alert type="warning" showIcon message={error} /> : null}

          <Card className="si-subpanel" title="Related Issues">
            {loading ? <Skeleton active paragraph={{ rows: 2 }} /> : null}
            {!loading && relatedIssues.length ? (
              <Flex gap={8} wrap>
                {relatedIssues.map((issue) => (
                  <Tag key={issue.id} color={issue.status === "ACTIVE" ? "red" : "blue"}>
                    {issue.name}
                  </Tag>
                ))}
              </Flex>
            ) : null}
            {!loading && !relatedIssues.length ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No related issues available." />
            ) : null}
          </Card>

          <Card className="si-subpanel" title={`Recent Contents (${formatNumber(totalItems)})`}>
            {loading ? <Skeleton active paragraph={{ rows: 5 }} /> : null}
            {!loading ? (
              <List
                className="si-source-content-list"
                dataSource={contents}
                locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No content found for this source." /> }}
                renderItem={(content) => (
                  <List.Item className="si-source-content-item">
                    <button className="si-source-content-row" type="button" onClick={() => onOpenContent(content)}>
                      <span>
                        <strong>{content.caption || "No caption available."}</strong>
                        <small>
                          {[content.primary_topic, content.location, content.issue_name, content.published_at ? formatDateTime(content.published_at) : null]
                            .filter(Boolean)
                            .join(" · ")}
                        </small>
                      </span>
                      <ArrowRightOutlined />
                    </button>
                  </List.Item>
                )}
              />
            ) : null}
          </Card>
        </Space>
      ) : null}
    </PortalDrawer>
  );
}

function uniqueSourceIssues(contents: SocialContentManagementItem[]) {
  const seen = new Set<number>();
  return contents.flatMap((content) => {
    if (!content.issue_id || !content.issue_name || seen.has(content.issue_id)) {
      return [];
    }
    seen.add(content.issue_id);
    return [{ id: content.issue_id, name: content.issue_name, status: content.issue_status }];
  });
}

function TopicDetailDrawer({
  onClose,
  onOpenContent,
  onOpenIssue,
  open,
  platform,
  query,
  topic,
}: {
  onClose: () => void;
  onOpenContent: (content: SocialContentManagementItem) => void;
  onOpenIssue: (issue: SocialIssueListItem) => void;
  open: boolean;
  platform: string;
  query: AnalyticsQuery;
  topic: TopicMetricItem | null;
}) {
  const [detail, setDetail] = useState<PortalTopicDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedSubtopic, setSelectedSubtopic] = useState<TopicMetricItem | null>(null);

  useEffect(() => {
    setSelectedSubtopic(null);
  }, [topic?.name]);

  useEffect(() => {
    if (!open || !topic) {
      setDetail(null);
      setError(null);
      setLoading(false);
      setSelectedSubtopic(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    getPortalTopicDetail(topic.name, query)
      .then((response) => {
        if (!cancelled) {
          setDetail(response);
        }
      })
      .catch((topicError) => {
        if (!cancelled) {
          setError(topicError instanceof Error ? topicError.message : "Detail topic gagal dimuat.");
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
  }, [open, query, topic]);

  const effectiveTopic = detail?.topic ?? topic?.name ?? "";

  return (
    <>
      <PortalDrawer className="si-drawer" width={560} title="Topic Detail" open={open} onClose={onClose} destroyOnClose>
        {loading ? <Skeleton active paragraph={{ rows: 8 }} /> : null}
        {error ? <Alert type="warning" showIcon message={error} /> : null}
        {!loading && !error && topic ? (
          <Space direction="vertical" size={16} className="full-width">
            <div className="si-drawer-hero">
              <Typography.Text className="platform">TOPIC</Typography.Text>
              <Typography.Title level={2}>{effectiveTopic}</Typography.Title>
              <Flex gap={10} wrap>
                <MetricBlock label="Volume" value={formatCompact(detail?.count ?? topic.count)} />
                <MetricBlock label="Previous" value={formatCompact(detail?.previous_count ?? topic.previous_count)} />
              </Flex>
              <GrowthPill value={detail?.growth_rate ?? topic.growth_rate} />
            </div>

            <Card className="si-subpanel" title="Top Subtopics">
              {detail && !detail.available ? <Alert type="warning" showIcon message={detail.reason || "Topic data unavailable."} /> : null}
              {detail?.subtopics.length ? (
                <TopicRankedBars items={detail.subtopics} onSelect={setSelectedSubtopic} />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No subtopic data available." />
              )}
            </Card>

            <Card className="si-subpanel" title="Related Issues">
              <List
                className="si-issue-list"
                dataSource={detail?.issues ?? []}
                locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No related issues available." /> }}
                renderItem={(issue, index) => (
                  <TrendingIssueCard index={index + 1} issue={issue} onOpen={() => onOpenIssue(issue)} />
                )}
              />
            </Card>
          </Space>
        ) : null}
      </PortalDrawer>
      <SubtopicContentDrawer
        onClose={() => setSelectedSubtopic(null)}
        onOpenContent={onOpenContent}
        open={Boolean(selectedSubtopic)}
        platform={platform}
        query={query}
        subtopic={selectedSubtopic}
        topic={effectiveTopic}
      />
    </>
  );
}

function SubtopicContentDrawer({
  onClose,
  onOpenContent,
  open,
  platform,
  query,
  subtopic,
  topic,
}: {
  onClose: () => void;
  onOpenContent: (content: SocialContentManagementItem) => void;
  open: boolean;
  platform: string;
  query: AnalyticsQuery;
  subtopic: TopicMetricItem | null;
  topic: string;
}) {
  const [contents, setContents] = useState<SocialContentManagementItem[]>([]);
  const [totalItems, setTotalItems] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dateWindow = useMemo(() => buildDateWindow(query), [query.dateRange]);

  useEffect(() => {
    setPage(1);
  }, [dateWindow.dateFrom, dateWindow.dateTo, platform, query.entity, query.location, query.search, subtopic?.name, topic]);

  useEffect(() => {
    if (!open || !subtopic || !topic) {
      setContents([]);
      setTotalItems(0);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    listManagedSocialContents({
      keyword: query.search || null,
      location: query.location || null,
      main_entity: query.entity || null,
      page,
      page_size: pageSize,
      platform,
      primary_topic: topic,
      published_from: dateWindow.dateFrom,
      published_to: dateWindow.dateTo,
      subtopic: subtopic.name,
    })
      .then((response) => {
        if (!cancelled) {
          setContents(response.items);
          setTotalItems(response.total_items);
        }
      })
      .catch((contentError) => {
        if (!cancelled) {
          setError(contentError instanceof Error ? contentError.message : "Konten subtopic gagal dimuat.");
          setContents([]);
          setTotalItems(0);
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
  }, [
    dateWindow.dateFrom,
    dateWindow.dateTo,
    open,
    page,
    pageSize,
    platform,
    query.entity,
    query.location,
    query.search,
    subtopic,
    topic,
  ]);

  const onPageChange = (nextPage: number, nextPageSize: number) => {
    setPageSize(nextPageSize);
    setPage(nextPageSize === pageSize ? nextPage : 1);
  };

  return (
    <PortalDrawer
      className="si-drawer"
      width={600}
      title="Subtopic Contents"
      open={open}
      onClose={onClose}
      destroyOnClose
    >
      {subtopic ? (
        <Space direction="vertical" size={16} className="full-width">
          <div className="si-drawer-hero">
            <Typography.Text className="platform">SUBTOPIC</Typography.Text>
            <Typography.Title level={3}>{subtopic.name}</Typography.Title>
            <Flex gap={10} wrap>
              <MetricBlock label="Topic" value={formatIssueTopicLabel(topic)} />
              <MetricBlock label="Volume" value={formatCompact(subtopic.count)} />
              <MetricBlock label="Previous" value={formatCompact(subtopic.previous_count)} />
            </Flex>
            <GrowthPill value={subtopic.growth_rate} />
          </div>

          <Flex className="si-subtopic-content-filters" gap={8} wrap>
            <Tag color="blue">{dateRangeLabel(query.dateRange)}</Tag>
            <Tag>{platform.toUpperCase()}</Tag>
            {query.entity ? <Tag>Entity: {query.entity}</Tag> : null}
            {query.location ? <Tag>Location: {query.location}</Tag> : null}
            {query.search.trim() ? <Tag>Search: {query.search.trim()}</Tag> : null}
          </Flex>

          {error ? <Alert type="warning" showIcon message={error} /> : null}

          <Card className="si-subpanel" title={`Content List (${formatNumber(totalItems)})`}>
            <List
              className="si-subtopic-content-list si-source-content-list"
              dataSource={loading ? [] : contents}
              loading={loading}
              locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No content found for this subtopic." /> }}
              renderItem={(content) => (
                <List.Item className="si-source-content-item">
                  <button className="si-source-content-row" type="button" onClick={() => onOpenContent(content)}>
                    <span>
                      <strong>{content.caption || "No caption available."}</strong>
                      <small>
                        {[
                          formatSourceLabel(content.author_username || ""),
                          content.location,
                          content.issue_name,
                          content.published_at ? formatDateTime(content.published_at) : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </small>
                    </span>
                    <ArrowRightOutlined />
                  </button>
                </List.Item>
              )}
            />
            <Flex className="si-subtopic-content-pagination" justify="flex-end">
              <Pagination
                current={page}
                disabled={loading}
                onChange={onPageChange}
                pageSize={pageSize}
                pageSizeOptions={[10, 20, 50]}
                showSizeChanger
                size="small"
                total={totalItems}
              />
            </Flex>
          </Card>
        </Space>
      ) : null}
    </PortalDrawer>
  );
}

function GrowthPill({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) {
    return null;
  }
  const tone = value > 0 ? "up" : value < 0 ? "down" : "flat";
  const sign = value > 0 ? "+" : "";
  return <span className={`si-growth-pill ${tone}`}>{sign}{formatPercent(value)}</span>;
}

export function OverviewQuickFilters({
  onQueryChange,
  query,
}: {
  onQueryChange: Dispatch<SetStateAction<AnalyticsQuery>>;
  query: AnalyticsQuery;
}) {
  const setDateRange = (dateRange: string) => {
    onQueryChange((current) => ({ ...current, dateRange }));
  };

  return (
    <Flex className="si-overview-quick-filters" align="center" gap={8} wrap>
      {overviewDateFilters.map((filter) => (
        <Button
          key={filter.value}
          className="si-overview-filter-button"
          size="small"
          type={query.dateRange === filter.value ? "primary" : "default"}
          onClick={() => setDateRange(filter.value)}
        >
          {filter.label}
        </Button>
      ))}
    </Flex>
  );
}

const overviewDateFilters = [
  { label: "Today", value: "1" },
  { label: "7 Days", value: "7" },
  { label: "30 Days", value: "30" },
] as const;

function dateRangeLabel(dateRange: string) {
  if (dateRange === "1") {
    return "Today";
  }
  if (dateRange === "30") {
    return "Last 30 days";
  }
  return "Last 7 days";
}

function geoRegionLevelLabel(level: GeoRegionLevel) {
  if (level === "province") {
    return "Province";
  }
  if (level === "regency") {
    return "Regency";
  }
  if (level === "district") {
    return "District";
  }
  return "Village";
}

function geoFocusLevel(level: GeoRegionLevel): GeoRegionLevel | null {
  if (level === "regency") {
    return "province";
  }
  if (level === "district") {
    return "regency";
  }
  if (level === "village") {
    return "district";
  }
  return null;
}

function geoFocusPlaceholder(level: GeoRegionLevel) {
  if (level === "regency") {
    return "Search province";
  }
  if (level === "district") {
    return "Search regency/city";
  }
  return "Search district";
}

function IssuesPage({
  onOpenIssue,
  portalData,
  query,
}: {
  onOpenIssue: (issue: SocialIssueListItem, tab?: IssueDrawerTab) => void;
  portalData: PortalData;
  query: AnalyticsQuery;
}) {
  const [quickFilter, setQuickFilter] = useState<IssueQuickFilter>("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [issueSearch, setIssueSearch] = useState(query.search);
  const [appliedIssueSearch, setAppliedIssueSearch] = useState(query.search.trim());
  const [issues, setIssues] = useState<SocialIssueListItem[]>([]);
  const [totalItems, setTotalItems] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dateWindow = useMemo(() => buildDateWindow(query), [query.dateRange]);
  const issueScopeKey = `${portalData.platform}|${dateWindow.dateFrom}|${dateWindow.dateTo}`;
  const [appliedScopeKey, setAppliedScopeKey] = useState(issueScopeKey);

  useEffect(() => {
    setPage(1);
    setAppliedScopeKey(issueScopeKey);
  }, [issueScopeKey]);

  useEffect(() => {
    const normalizedSearch = query.search.trim();
    setIssueSearch(query.search);
    setAppliedIssueSearch(normalizedSearch);
    setPage(1);
  }, [query.search]);

  useEffect(() => {
    if (appliedScopeKey !== issueScopeKey) {
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    listSocialIssues({
      date_from: dateWindow.dateFrom,
      date_to: dateWindow.dateTo,
      page,
      page_size: pageSize,
      platform: portalData.platform,
      rapid_growth: quickFilter === "rapid_growth" ? true : undefined,
      search: appliedIssueSearch || undefined,
      sort: "recommended",
      status: quickFilterStatus(quickFilter),
    })
      .then((response) => {
        if (!cancelled) {
          setIssues(response.items);
          setTotalItems(response.total_items);
        }
      })
      .catch((issueError) => {
        if (!cancelled) {
          setError(issueError instanceof Error ? issueError.message : "Issue list gagal dimuat.");
          setIssues([]);
          setTotalItems(0);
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
  }, [appliedIssueSearch, appliedScopeKey, dateWindow.dateFrom, dateWindow.dateTo, issueScopeKey, page, pageSize, portalData.platform, quickFilter]);

  const onPageChange = (nextPage: number, nextPageSize: number) => {
    setPageSize(nextPageSize);
    setPage(nextPageSize === pageSize ? nextPage : 1);
  };
  const applyIssueSearch = (value: string) => {
    const normalizedSearch = value.trim();
    setIssueSearch(value);
    setAppliedIssueSearch(normalizedSearch);
    setPage(1);
  };

  return (
    <div className="si-page-stack">
      <Card className="si-panel">
        <Flex justify="space-between" align="center" gap={16} wrap>
          <div>
            <Typography.Title level={3}>Issue mana yang perlu diperhatikan?</Typography.Title>
            <Typography.Text type="secondary">Public issue list hides ML diagnostics and focuses on decision context.</Typography.Text>
          </div>
          <Flex align="center" gap={10} wrap>
            <Input.Search
              allowClear
              placeholder="Search issues"
              style={{ width: 280 }}
              value={issueSearch}
              onChange={(event) => {
                setIssueSearch(event.target.value);
                if (!event.target.value && appliedIssueSearch) {
                  applyIssueSearch("");
                }
              }}
              onSearch={applyIssueSearch}
            />
            <Flex className="si-quick-filter-bar" gap={8} wrap>
              {quickFilters.map((filter) => (
                <Button
                  key={filter.value}
                  size="small"
                  type={quickFilter === filter.value ? "primary" : "default"}
                  onClick={() => {
                    setQuickFilter(filter.value);
                    setPage(1);
                  }}
                >
                  {filter.label}
                </Button>
              ))}
            </Flex>
          </Flex>
        </Flex>
      </Card>

      {error ? <Alert type="warning" showIcon message={error} /> : null}
      <List
        className="si-issue-page-list"
        dataSource={issues}
        loading={loading}
        locale={{
          emptyText: (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={appliedIssueSearch ? `No issues match "${appliedIssueSearch}".` : "No issues found."}
            />
          ),
        }}
        renderItem={(issue) => (
          <IssueListCard
            issue={issue}
            onOpen={() => onOpenIssue(issue)}
          />
        )}
      />
      <Flex className="si-issue-pagination" justify="flex-end">
        <Pagination
          current={page}
          disabled={loading}
          onChange={onPageChange}
          pageSize={pageSize}
          pageSizeOptions={[10, 20, 50]}
          showSizeChanger
          size="small"
          total={totalItems}
        />
      </Flex>
    </div>
  );
}

const quickFilters: Array<{ label: string; value: IssueQuickFilter }> = [
  { label: "All", value: "all" },
  { label: "Rapid Growth", value: "rapid_growth" },
  { label: "Active", value: "active" },
  { label: "Cooling Down", value: "cooling_down" },
  { label: "Closed", value: "closed" },
];

function quickFilterStatus(filter: IssueQuickFilter): "ACTIVE" | "COOLING_DOWN" | "CLOSED" | undefined {
  if (filter === "active") {
    return "ACTIVE";
  }
  if (filter === "cooling_down") {
    return "COOLING_DOWN";
  }
  if (filter === "closed") {
    return "CLOSED";
  }
  return undefined;
}

function roundCoordinate(value: number) {
  return Math.round(value * 10000) / 10000;
}

function normalizeViewport(viewport: GeoMapViewport): GeoMapViewport {
  return {
    north: roundCoordinate(viewport.north),
    south: roundCoordinate(viewport.south),
    east: roundCoordinate(viewport.east),
    west: roundCoordinate(viewport.west),
    zoom: viewport.zoom,
    canShowDetails: viewport.canShowDetails,
  };
}

function isSameViewport(current: GeoMapViewport | null, next: GeoMapViewport) {
  return (
    current?.north === next.north &&
    current.south === next.south &&
    current.east === next.east &&
    current.west === next.west &&
    current.zoom === next.zoom
  );
}

function GeographicPage({
  geoFocusRegion,
  geoRegionLevel,
  onGeoFocusRegionChange,
  onOpenContent,
  onOpenRegion,
  onRegionLevelChange,
  portalData,
  query,
  selectedRegion,
}: {
  geoFocusRegion: GeoRegionItem | null;
  geoRegionLevel: GeoRegionLevel;
  onGeoFocusRegionChange: (region: GeoRegionItem | null) => void;
  onOpenContent: (content: OpenableContent) => void;
  onOpenRegion: (region: GeoRegionItem) => void;
  onRegionLevelChange: (level: GeoRegionLevel) => void;
  portalData: PortalData;
  query: AnalyticsQuery;
  selectedRegion: GeoRegionItem | null;
}) {
  const [points, setPoints] = useState<GeoPointItem[]>([]);
  const [mapViewport, setMapViewport] = useState<GeoMapViewport | null>(null);
  const [isPointsLoading, setIsPointsLoading] = useState(false);
  const [pointsError, setPointsError] = useState<string | null>(null);
  const [focusSearch, setFocusSearch] = useState("");
  const [focusOptions, setFocusOptions] = useState<GeoRegionItem[]>([]);
  const [focusLoading, setFocusLoading] = useState(false);
  const topRegion = portalData.geoSummary?.top_province ?? portalData.geoRegions[0] ?? null;
  const fastestGrowth = portalData.geoSummary?.fastest_growing_region ?? null;
  const fastestGrowthAvailable = Boolean(fastestGrowth?.available && fastestGrowth.region_name);
  const dateWindow = useMemo(() => buildDateWindow(query), [query.dateRange]);
  const activeRangeLabel = dateRangeLabel(query.dateRange);
  const scopedIssue = query.issueId ? portalData.issues.find((issue) => issue.id === query.issueId) ?? null : null;
  const geoScopeLabel = query.issueId ? `Issue: ${scopedIssue?.issue_name ?? `#${query.issueId}`}` : "All issues";
  const focusLevel = geoFocusLevel(geoRegionLevel);
  const focusSelectOptions = useMemo(() => {
    const byCode = new Map<string, GeoRegionItem>();
    if (geoFocusRegion) {
      byCode.set(geoFocusRegion.region_code, geoFocusRegion);
    }
    focusOptions.forEach((region) => byCode.set(region.region_code, region));
    return Array.from(byCode.values());
  }, [focusOptions, geoFocusRegion]);
  const handleViewportChange = useCallback((viewport: GeoMapViewport) => {
    const nextViewport = normalizeViewport(viewport);
    setMapViewport((current) => (isSameViewport(current, nextViewport) ? current : nextViewport));
  }, []);

  useEffect(() => {
    setFocusSearch("");
    setFocusOptions([]);
    setFocusLoading(false);
  }, [focusLevel]);

  useEffect(() => {
    setPoints([]);
    setPointsError(null);
  }, [geoFocusRegion?.region_code]);

  useEffect(() => {
    const normalizedSearch = focusSearch.trim();
    if (!focusLevel || normalizedSearch.length < 2) {
      setFocusOptions([]);
      setFocusLoading(false);
      return;
    }

    let cancelled = false;
    setFocusLoading(true);
    const timer = window.setTimeout(() => {
      getGeoIntelligenceRegions({
        end_date: dateWindow.dateTo,
        issue_id: query.issueId ?? null,
        level: focusLevel,
        limit: 20,
        platform: portalData.platform,
        primary_topic: query.topic || null,
        search: normalizedSearch,
        start_date: dateWindow.dateFrom,
      })
        .then((response) => {
          if (!cancelled) {
            setFocusOptions(response.items);
          }
        })
        .catch(() => {
          if (!cancelled) {
            setFocusOptions([]);
          }
        })
        .finally(() => {
          if (!cancelled) {
            setFocusLoading(false);
          }
        });
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [dateWindow.dateFrom, dateWindow.dateTo, focusLevel, focusSearch, portalData.platform, query.issueId, query.topic]);

  useEffect(() => {
    if (!mapViewport) {
      setPoints([]);
      setPointsError(null);
      setIsPointsLoading(false);
      return;
    }

    let cancelled = false;
    setIsPointsLoading(true);
    setPointsError(null);
    setPoints([]);

    void getGeoIntelligencePoints({
      east: mapViewport.east,
      end_date: dateWindow.dateTo,
      issue_id: query.issueId ?? null,
      limit: 500,
      north: mapViewport.north,
      platform: portalData.platform,
      primary_topic: query.topic || null,
      south: mapViewport.south,
      start_date: dateWindow.dateFrom,
      west: mapViewport.west,
    })
      .then((pointResponse) => {
        if (!cancelled) {
          setPoints(pointResponse.items);
        }
      })
      .catch((pointError) => {
        if (!cancelled) {
          setPoints([]);
          setPointsError(pointError instanceof Error ? pointError.message : "Titik geo portal gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsPointsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [dateWindow.dateFrom, dateWindow.dateTo, mapViewport, portalData.platform, query.issueId, query.topic]);

  return (
    <div className="si-page-stack">
      <Card className="si-panel">
        <Flex justify="space-between" align="center" gap={16} wrap>
          <div>
            <Typography.Title level={3}>Geographic Intelligence</Typography.Title>
            <Typography.Text type="secondary">
              Data through {formatTimeOnly(new Date().toISOString())} · {activeRangeLabel} · {geoScopeLabel}
            </Typography.Text>
          </div>
        </Flex>
      </Card>

      <Row gutter={[14, 14]}>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard
            icon={<GlobalOutlined />}
            label="Regions Detected"
            value={portalData.loading ? "Loading" : formatNumber(portalData.geoSummary?.region_count ?? 0)}
            note={`${geoRegionLevelLabel(geoRegionLevel)} hierarchy · ${activeRangeLabel}`}
          />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard
            icon={<FileTextOutlined />}
            label="Geo-linked Contents"
            value={portalData.loading ? "Loading" : formatCompact(portalData.geoSummary?.total_geocoded_content ?? 0)}
            note={`Matched or partial matched · ${activeRangeLabel}`}
          />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard
            icon={<EnvironmentOutlined />}
            label="Top Province"
            value={portalData.loading ? "Loading" : topRegion?.region_name ?? "-"}
            note={topRegion ? `${formatCompact(topRegion.content_count)} contents · ${activeRangeLabel}` : "No region data."}
          />
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <PortalKpiCard
            icon={<LineChartOutlined />}
            label="Fastest Growing Region"
            value={portalData.loading ? "Loading" : fastestGrowthAvailable ? fastestGrowth?.region_name ?? "-" : "-"}
            note={
              fastestGrowthAvailable
                ? `${formatCompact(fastestGrowth?.current_value)} vs ${formatCompact(fastestGrowth?.previous_value)} · ${formatPercent(
                    fastestGrowth?.growth_percent,
                  )}`
                : growthUnavailableLabel()
            }
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} xxl={15}>
          <Card
            className="si-panel portal-geo-map-card"
            title="Indonesia Map"
            extra={
              <Flex className="portal-geo-map-controls" align="center" gap={8} wrap>
                <Segmented
                  size="small"
                  value={geoRegionLevel}
                  onChange={(value) => onRegionLevelChange(value as GeoRegionLevel)}
                  options={[
                    { label: "Province", value: "province" },
                    { label: "Regency", value: "regency" },
                    { label: "District", value: "district" },
                    { label: "Village", value: "village" },
                  ]}
                />
                {focusLevel ? (
                  <Select
                    allowClear
                    className="portal-geo-focus-select"
                    filterOption={false}
                    loading={focusLoading}
                    notFoundContent={
                      focusLoading
                        ? "Loading..."
                        : focusSearch.trim().length < 2
                          ? "Type at least 2 characters"
                          : "No area found"
                    }
                    optionFilterProp="label"
                    options={focusSelectOptions.map((region) => ({
                      label: region.region_name,
                      value: region.region_code,
                    }))}
                    placeholder={geoFocusPlaceholder(geoRegionLevel)}
                    showSearch
                    size="small"
                    value={geoFocusRegion?.region_code}
                    onChange={(regionCode) => {
                      const selectedFocus = focusSelectOptions.find((region) => region.region_code === regionCode) ?? null;
                      onGeoFocusRegionChange(selectedFocus);
                    }}
                    onClear={() => onGeoFocusRegionChange(null)}
                    onSearch={setFocusSearch}
                  />
                ) : null}
                <Tag>{isPointsLoading ? "loading location points" : `${formatNumber(points.length)} content location points`}</Tag>
              </Flex>
            }
          >
            <PortalGeoIntelligenceMap
              level={geoRegionLevel}
              focusRegion={geoFocusRegion}
              focusRegionLevel={focusLevel}
              loading={portalData.loading}
              onPointSelect={(point) => onOpenContent({ id: point.social_content_id, platform: portalData.platform })}
              onRegionSelect={onOpenRegion}
              onViewportChange={handleViewportChange}
              points={points}
              pointsError={pointsError}
              pointsLoading={isPointsLoading}
              regions={portalData.geoRegions}
              selectedRegionCode={selectedRegion?.region_code ?? null}
            />
            <ScopeNote />
          </Card>
        </Col>
        <Col xs={24} xxl={9}>
          <Card className="si-panel" title="Top Regions">
            <List
              className="si-region-list"
              dataSource={portalData.geoRegions.slice(0, 10)}
              locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No geographic data available." /> }}
              renderItem={(region, index) => (
                  <List.Item className="si-region-row" onClick={() => onOpenRegion(region)}>
                    <span className="si-rank">{index + 1}</span>
                    <div>
                      <Typography.Text strong>{region.region_name}</Typography.Text>
                      <Typography.Text type="secondary">
                        {formatCompact(region.content_count)} contents · {formatNumber(region.issue_count)} active issues
                      </Typography.Text>
                    </div>
                    <Button type="text" icon={<ArrowRightOutlined />} onClick={() => onOpenRegion(region)} />
                  </List.Item>
              )}
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
}

function TrendingIssueCard({
  index,
  issue,
  onOpen,
  showSummary = true,
}: {
  index: number;
  issue: SocialIssueListItem;
  onOpen: () => void;
  showSummary?: boolean;
}) {
  return (
    <List.Item className={`si-trending-item${showSummary ? "" : " compact"}`} onClick={onOpen}>
      <span className="si-issue-rank">#{index}</span>
      <div className="si-issue-main">
        <Flex className="si-trending-heading" align="center" gap={8} wrap>
          <Typography.Title level={4}>{issue.issue_name}</Typography.Title>
          <LifecycleBadge status={issue.status} />
        </Flex>
        {showSummary ? (
          <Typography.Paragraph className="si-trending-summary" type="secondary">
            {issue.canonical_event_summary || buildIssueImportanceSummary(issue)}
          </Typography.Paragraph>
        ) : null}
        <Flex className="si-issue-meta" gap={14} wrap>
          <span>{formatCompact(issue.content_count)} Contents</span>
          <span>
            <EnvironmentOutlined /> {issueLocation(issue)}
          </span>
          <span>
            <ClockCircleOutlined /> {timeAgo(issue.last_seen_at)}
          </span>
        </Flex>
      </div>
      <Button type="text" icon={<ArrowRightOutlined />} />
    </List.Item>
  );
}

function IssueListCard({
  issue,
  onOpen,
}: {
  issue: SocialIssueListItem;
  onOpen: () => void;
}) {
  const warning = getIssueWarningSignal(issue);
  const metadata = buildIssueListMetadata(issue);
  const chips = buildIssueListChips(issue);
  const visibleChips = chips.slice(0, 3);
  const hiddenChipCount = Math.max(0, chips.length - visibleChips.length);
  const openFromKeyboard = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onOpen();
    }
  };

  return (
    <List.Item className="si-issue-card" onClick={onOpen} onKeyDown={openFromKeyboard} role="button" tabIndex={0}>
      <div className="si-issue-card-content">
        <div className="si-issue-card-main">
          <Flex className="si-issue-badges" gap={8} wrap>
            <LifecycleBadge status={issue.status} />
            {warning ? <WarningBadge signal={warning} /> : null}
            <Tag>{formatIssueTopicLabel(issue.primary_topic)}</Tag>
          </Flex>
          <div>
            <Typography.Title level={3}>{issue.issue_name}</Typography.Title>
            <Typography.Paragraph className="si-issue-card-summary" type="secondary">
              {issue.canonical_event_summary || buildIssueImportanceSummary(issue)}
            </Typography.Paragraph>
          </div>
          <IssueListMetadata items={metadata} />
          {visibleChips.length ? (
            <Flex className="si-issue-tags" gap={8} wrap>
              {visibleChips.map((chip) => (
                <Tag
                  key={`${chip.kind}-${chip.label}`}
                  icon={chip.kind === "location" ? <EnvironmentOutlined /> : undefined}
                >
                  {chip.label}
                </Tag>
              ))}
              {hiddenChipCount ? <Tag>+{hiddenChipCount}</Tag> : null}
            </Flex>
          ) : null}
        </div>
        <span className="si-issue-card-arrow" aria-hidden="true">
          <ArrowRightOutlined />
        </span>
      </div>
    </List.Item>
  );
}

type IssueListMetadataItem = {
  className?: string;
  value: ReactNode;
};

function IssueListMetadata({ items }: { items: IssueListMetadataItem[] }) {
  return (
    <div className="si-issue-list-meta">
      {items.map((item, index) => (
        <span className={item.className} key={index}>
          {item.value}
        </span>
      ))}
    </div>
  );
}

function buildIssueListMetadata(issue: SocialIssueListItem): IssueListMetadataItem[] {
  const metadata: IssueListMetadataItem[] = [
    { value: `${formatCompact(issue.content_count)} contents` },
  ];
  const growth = issueListGrowth(issue);
  const analyzedCommentCount = issueAnalyzedCommentCount(issue);

  if (growth) {
    metadata.push(growth);
  }
  if (analyzedCommentCount !== null) {
    metadata.push({ value: `${formatCompact(analyzedCommentCount)} comments analyzed` });
  }
  if (issue.last_seen_at) {
    metadata.push({ value: timeAgo(issue.last_seen_at) });
  }

  return metadata;
}

function issueListGrowth(issue: SocialIssueListItem): IssueListMetadataItem | null {
  let growthPercent: number | null = null;
  if (issue.growth) {
    growthPercent =
      issue.growth.available && isFiniteNumber(issue.growth.growth_percent)
        ? Number(issue.growth.growth_percent)
        : null;
  } else if (issue.metrics_calculated_at && isFiniteNumber(issue.growth_rate)) {
    growthPercent = Number(issue.growth_rate) * 100;
  }

  if (growthPercent === null) {
    return null;
  }
  const tone = growthPercent > 0 ? "up" : growthPercent < 0 ? "down" : "flat";
  const sign = growthPercent > 0 ? "+" : "";
  const arrow = growthPercent > 0 ? "↑" : growthPercent < 0 ? "↓" : "";

  return {
    className: `si-issue-growth-inline ${tone}`,
    value: `${arrow} ${sign}${formatPercent(growthPercent)}`.trim(),
  };
}

const issueTopicLabels: Record<string, string> = {
  DISASTER: "Disaster",
  ENTERTAINMENT_LIFEART_CULTURE: "Entertainment, Lifestyle & Culture",
  ENVIRONMENT_DISASTER: "Environment & Disaster",
  LAW_CRIME: "Law & Crime",
  POLITICS_GOVERNMENT: "Politics & Government",
  TECHNOLOGY_CYBER: "Technology & Cyber",
};

function formatIssueTopicLabel(value: string) {
  const normalized = value.trim().toUpperCase();
  return issueTopicLabels[normalized] ?? formatLabel(value);
}

function issueAnalyzedCommentCount(issue: SocialIssueListItem) {
  const issueWithCommentMetrics = issue as SocialIssueListItem & {
    analyzed_comment_count?: number | null;
    analyzed_comments_count?: number | null;
    comment_analyzed_count?: number | null;
  };
  const value =
    issueWithCommentMetrics.analyzed_comment_count ??
    issueWithCommentMetrics.analyzed_comments_count ??
    issueWithCommentMetrics.comment_analyzed_count;

  return isFiniteNumber(value) ? Number(value) : null;
}

function buildIssueListChips(issue: SocialIssueListItem) {
  const chips: Array<{ kind: "location" | "entity"; label: string }> = [];
  const location = issueLocation(issue);
  if (isPublicIssueChip(location, "Location unavailable")) {
    chips.push({ kind: "location", label: location });
  }

  issueEntities(issue).forEach((entity) => {
    if (!isPublicIssueChip(entity, "Entity unavailable")) {
      return;
    }
    const isDuplicate = chips.some((chip) => chip.label.toLowerCase() === entity.toLowerCase());
    if (!isDuplicate) {
      chips.push({ kind: "entity", label: entity });
    }
  });

  return chips;
}

function isPublicIssueChip(value: string, unavailableLabel: string) {
  const normalized = value.trim().toLowerCase();
  return Boolean(normalized) && normalized !== unavailableLabel.toLowerCase();
}

function isFiniteNumber(value: number | string | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return false;
  }
  return Number.isFinite(Number(value));
}

function IssueDrawer({
  issue,
  onClose,
  onOpenContent,
  onTabChange,
  open,
  platform,
  tab,
}: {
  issue: SocialIssueListItem | null;
  onClose: () => void;
  onOpenContent: (content: SocialIssueContentItem) => void;
  onTabChange: (tab: IssueDrawerTab) => void;
  open: boolean;
  platform: string;
  tab: IssueDrawerTab;
}) {
  const [detail, setDetail] = useState<SocialIssueDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [audience, setAudience] = useState<PortalIssueAudienceResponse | null>(null);
  const [audienceError, setAudienceError] = useState<string | null>(null);
  const [audienceLoading, setAudienceLoading] = useState(false);
  const [geographic, setGeographic] = useState<PortalIssueGeographicResponse | null>(null);
  const [geographicError, setGeographicError] = useState<string | null>(null);
  const [geographicLoading, setGeographicLoading] = useState(false);

  useEffect(() => {
    if (!issue || !open) {
      setDetail(null);
      setError(null);
      setLoading(false);
      setAudience(null);
      setAudienceError(null);
      setAudienceLoading(false);
      setGeographic(null);
      setGeographicError(null);
      setGeographicLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    setAudience(null);
    setAudienceError(null);
    setAudienceLoading(false);
    setGeographic(null);
    setGeographicError(null);
    setGeographicLoading(false);
    getSocialIssueDetail(issue.id, platform)
      .then((response) => {
        if (!cancelled) {
          setDetail(response);
          setAudience(response.conversation);
        }
      })
      .catch((detailError) => {
        if (!cancelled) {
          setError(detailError instanceof Error ? detailError.message : "Issue detail gagal dimuat.");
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
  }, [issue, open, platform]);

  useEffect(() => {
    if (!issue || !open || tab !== "audience" || audience) {
      return;
    }
    let cancelled = false;
    setAudienceLoading(true);
    setAudienceError(null);
    getSocialIssueAudience(issue.id, platform)
      .then((response) => {
        if (!cancelled) {
          setAudience(response);
        }
      })
      .catch((audienceFetchError) => {
        if (!cancelled) {
          setAudienceError(audienceFetchError instanceof Error ? audienceFetchError.message : "Audience issue gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setAudienceLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [audience, issue, open, platform, tab]);

  useEffect(() => {
    if (!issue || !open || tab !== "geographic" || geographic) {
      return;
    }
    let cancelled = false;
    setGeographicLoading(true);
    setGeographicError(null);
    getSocialIssueGeographic(issue.id, platform)
      .then((response) => {
        if (!cancelled) {
          setGeographic(response);
        }
      })
      .catch((geographicFetchError) => {
        if (!cancelled) {
          setGeographicError(
            geographicFetchError instanceof Error ? geographicFetchError.message : "Geographic issue gagal dimuat.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setGeographicLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [geographic, issue, open, platform, tab]);

  const data = detail ?? issue;

  return (
    <PortalDrawer className="si-drawer" width={560} open={open} onClose={onClose} title="Issue Drawer" destroyOnClose>
      {data ? (
        <Space direction="vertical" size={16} className="full-width">
          <div className="si-drawer-hero">
            <Flex justify="space-between" gap={12} align="flex-start">
              <Flex gap={8} wrap>
                <LifecycleBadge status={data.status} />
                {getIssueWarningSignal(data) ? <WarningBadge signal={getIssueWarningSignal(data) as string} /> : null}
              </Flex>
              <FreshnessIndicator compact label="Updated" value={data.last_seen_at} />
            </Flex>
            <Typography.Title level={2}>{data.issue_name}</Typography.Title>
            <Typography.Paragraph>{data.canonical_event_summary || buildIssueImportanceSummary(data)}</Typography.Paragraph>
            <Flex gap={8} wrap>
              <Tag icon={<EnvironmentOutlined />}>{issueLocation(data)}</Tag>
              {issueEntities(data).slice(0, 4).map((entity) => (
                <Tag key={entity}>{entity}</Tag>
              ))}
            </Flex>
          </div>

          <Segmented
            block
            value={tab}
            onChange={(value) => onTabChange(value as IssueDrawerTab)}
            options={[
              { label: "Overview", value: "overview" },
              { label: "Audience", value: "audience" },
              { label: "Geographic", value: "geographic" },
            ]}
          />

          {loading ? <Skeleton active paragraph={{ rows: 8 }} /> : null}
          {error ? <Alert type="warning" showIcon message={error} /> : null}
          {!loading && tab === "overview" ? (
            <IssueOverviewTab detail={detail} issue={data} onOpenContent={onOpenContent} platform={platform} />
          ) : null}
          {!loading && tab === "audience" ? (
            <IssueAudienceTab
              audience={audience}
              error={audienceError}
              issue={data}
              loading={audienceLoading}
              platform={platform}
            />
          ) : null}
          {!loading && tab === "geographic" ? (
            <IssueGeographicTab
              detail={detail}
              error={geographicError}
              geographic={geographic}
              issue={data}
              loading={geographicLoading}
              onOpenContent={onOpenContent}
              platform={platform}
            />
          ) : null}
        </Space>
      ) : null}
    </PortalDrawer>
  );
}

function IssueOverviewTab({
  detail,
  issue,
  onOpenContent,
  platform,
}: {
  detail: SocialIssueDetail | null;
  issue: SocialIssueListItem;
  onOpenContent: (content: SocialIssueContentItem) => void;
  platform: PlatformName;
}) {
  const contents = detail?.contents ?? [];
  const [evidencePage, setEvidencePage] = useState(1);
  const evidencePageSize = 5;
  const evidenceStart = (evidencePage - 1) * evidencePageSize;
  const pagedContents = contents.slice(evidenceStart, evidenceStart + evidencePageSize);

  useEffect(() => {
    setEvidencePage(1);
  }, [issue.id, contents.length]);

  return (
    <Space direction="vertical" size={16} className="full-width">
      <Card className="si-subpanel" title="Why This Issue Matters">
        <Typography.Paragraph>{buildIssueImportanceSummary(issue)}</Typography.Paragraph>
        <Typography.Text type="secondary">This summary is deterministic from issue metrics and does not add free-form LLM narrative.</Typography.Text>
      </Card>
      <Row gutter={[10, 10]}>
        <Col xs={24} sm={12}>
          <MetricBlock label="Contents" value={formatCompact(issue.content_count)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Growth" value={growthUnavailableLabel()} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Reported Comments" value="Unavailable" />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Analyzed Comments" value="Unavailable" />
        </Col>
      </Row>
      <Descriptions className="si-descriptions" size="small" column={1} bordered>
        <Descriptions.Item label="First Detected">{formatDateTime(issue.first_seen_at)}</Descriptions.Item>
        <Descriptions.Item label="Last Seen">{formatDateTime(issue.last_seen_at)}</Descriptions.Item>
        <Descriptions.Item label="Main Location">{issueLocation(issue)}</Descriptions.Item>
        <Descriptions.Item label="Entities">{issueEntities(issue).join(", ")}</Descriptions.Item>
        <Descriptions.Item label="Scope">{issue.issue_scope}</Descriptions.Item>
        <Descriptions.Item label="Event Type">{issue.event_type || "-"}</Descriptions.Item>
      </Descriptions>
      <Card className="si-subpanel" title="Content Evidence">
        <List
          dataSource={pagedContents}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No content evidence available for this issue." /> }}
          renderItem={(content) => (
            <List.Item className="si-evidence-row" onClick={() => onOpenContent(content)}>
              <EvidenceThumbnail content={content} platform={platform} />
              <div>
                <Typography.Text className="platform">{content.author_username || "Source account unavailable"}</Typography.Text>
                <Typography.Paragraph ellipsis={{ rows: 2 }}>{content.caption || "No caption available."}</Typography.Paragraph>
                <Typography.Text type="secondary">{formatDateTime(content.published_at)} · {content.location || issueLocation(issue)}</Typography.Text>
              </div>
              <Button type="text" icon={<ArrowRightOutlined />} />
            </List.Item>
          )}
        />
        {contents.length > evidencePageSize ? (
          <Flex className="si-evidence-pagination" justify="flex-end">
            <Pagination
              current={evidencePage}
              pageSize={evidencePageSize}
              showSizeChanger={false}
              size="small"
              total={contents.length}
              onChange={setEvidencePage}
            />
          </Flex>
        ) : null}
      </Card>
    </Space>
  );
}

function EvidenceThumbnail({ content, platform }: { content: SocialIssueContentItem; platform: PlatformName }) {
  if (!content.media_url) {
    return <div className="si-thumb" />;
  }

  const mediaUrl = contentMediaDisplayUrl(content.content_id, platform);

  return (
    <div className="si-thumb media">
      {isVideoMedia(content.media_type, content.content_type, content.media_url) ? (
        <video muted playsInline preload="metadata" src={mediaUrl} />
      ) : (
        <img alt={content.caption || "Content media"} loading="lazy" src={mediaUrl} />
      )}
    </div>
  );
}

function IssueAudienceTab({
  audience,
  error,
  issue,
  loading,
  platform,
}: {
  audience: PortalIssueAudienceResponse | null;
  error: string | null;
  issue: SocialIssueListItem;
  loading: boolean;
  platform: string;
}) {
  const [trendMode, setTrendMode] = useState<IssueTrendMode>("share");
  const [commentsOpen, setCommentsOpen] = useState(false);
  const [commentsPage, setCommentsPage] = useState(1);
  const [comments, setComments] = useState<PortalIssueCommentsResponse | null>(null);
  const [commentsLoading, setCommentsLoading] = useState(false);
  const [commentsError, setCommentsError] = useState<string | null>(null);
  const sentimentTotal = audience ? distributionTotal(audience.sentiment_distribution) : 0;
  const emotionTotal = audience ? distributionTotal(audience.emotion_distribution) : 0;
  const hasAudience = Boolean(audience?.analyzed_comment_count);

  useEffect(() => {
    if (!commentsOpen) {
      return;
    }
    let cancelled = false;
    setCommentsLoading(true);
    setCommentsError(null);
    listSocialIssueAnalyzedComments(issue.id, platform, { page: commentsPage, page_size: 10 })
      .then((response) => {
        if (!cancelled) {
          setComments(response);
        }
      })
      .catch((commentError) => {
        if (!cancelled) {
          setCommentsError(commentError instanceof Error ? commentError.message : "Komentar audience issue gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setCommentsLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [commentsOpen, commentsPage, issue.id, platform]);

  return (
    <Space direction="vertical" size={16} className="full-width">
      {loading ? <Skeleton active paragraph={{ rows: 5 }} /> : null}
      {error ? <Alert type="warning" showIcon message={error} /> : null}
      {!loading && !error && !hasAudience ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No analyzed audience data is available for this issue." />
      ) : null}

      <Row gutter={[10, 10]}>
        <Col xs={24} sm={12}>
          <MetricBlock label="Analyzed Comments" value={formatCompact(audience?.analyzed_comment_count ?? 0)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Analyzed Contents" value={formatCompact(audience?.analyzed_content_count ?? 0)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Negative Sentiment" value={formatPercent(audience?.negative_sentiment_percentage ?? 0)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Dominant Emotion" value={audience?.dominant_emotion || "-"} />
        </Col>
      </Row>

      <Card className="si-subpanel" title="Sentiment Distribution">
        <MiniDistribution title="Sentiment" items={distributionRecordItems(audience?.sentiment_distribution ?? {}, sentimentTotal)} />
      </Card>

      <Card className="si-subpanel" title="Emotion Distribution">
        <MiniDistribution title="Emotion" items={distributionRecordItems(audience?.emotion_distribution ?? {}, emotionTotal)} />
      </Card>

      <Card
        className="si-subpanel"
        title="Sentiment Trend"
        extra={
          <Segmented
            size="small"
            value={trendMode}
            options={[
              { label: "Share %", value: "share" },
              { label: "Volume", value: "volume" },
            ]}
            onChange={(value) => setTrendMode(value as IssueTrendMode)}
          />
        }
      >
        {audience?.sentiment_trend.length ? (
          <ReactECharts className="si-drawer-chart" option={issueSentimentTrendOption(audience.sentiment_trend, trendMode)} />
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No sentiment trend is available for this issue." />
        )}
      </Card>

      <Card className="si-subpanel" title="Comment Word Cloud">
        <IssueCommentWordCloud issueId={issue.id} platform={platform} />
      </Card>

      <Card className="si-subpanel" title="Representative Comments">
        <List
          className="si-comment-list compact"
          dataSource={(audience?.representative_comments ?? []).slice(0, 5)}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No representative comments available." /> }}
          renderItem={(comment) => (
            <List.Item className="si-comment-item">
              <div className="si-comment-card">
                <Flex justify="space-between" gap={10} wrap>
                  <Typography.Text strong>{comment.username || "-"}</Typography.Text>
                  <Typography.Text type="secondary">{formatCompact(comment.like_count)} likes</Typography.Text>
                </Flex>
                <Typography.Paragraph ellipsis={{ rows: 3, expandable: true }}>
                  {comment.text || "No comment text."}
                </Typography.Paragraph>
                <Space size={6} wrap>
                  {comment.sentiment ? <Tag color={commentSentimentColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
                  {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
                  {comment.content_id ? <Tag>Content #{comment.content_id}</Tag> : null}
                </Space>
              </div>
            </List.Item>
          )}
        />
        <Button
          className="si-inline-action"
          disabled={!hasAudience}
          size="small"
          type="link"
          onClick={() => {
            setCommentsPage(1);
            setCommentsOpen(true);
          }}
        >
          View all analyzed comments
        </Button>
      </Card>

      <Card className="si-subpanel" title="Conversation Narratives">
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Issue-level conversation narratives are not available yet." />
      </Card>

      <IssueAnalyzedCommentsModal
        comments={comments}
        error={commentsError}
        loading={commentsLoading}
        open={commentsOpen}
        page={commentsPage}
        onClose={() => setCommentsOpen(false)}
        onPageChange={setCommentsPage}
      />
    </Space>
  );
}

function IssueAnalyzedCommentsModal({
  comments,
  error,
  loading,
  onClose,
  onPageChange,
  open,
  page,
}: {
  comments: PortalIssueCommentsResponse | null;
  error: string | null;
  loading: boolean;
  onClose: () => void;
  onPageChange: (page: number) => void;
  open: boolean;
  page: number;
}) {
  return (
    <PortalModal
      className="si-comment-cluster-modal"
      footer={null}
      open={open}
      title="Analyzed Comments"
      width="min(720px, 96vw)"
      onCancel={onClose}
    >
      {loading ? <Skeleton active paragraph={{ rows: 5 }} /> : null}
      {error ? <Alert type="warning" showIcon message={error} /> : null}
      {!loading && !error ? (
        <>
          <List
            className="si-comment-list compact"
            dataSource={comments?.items ?? []}
            locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No analyzed comments available." /> }}
            renderItem={(comment) => (
              <List.Item className="si-comment-item">
                <div className="si-comment-card">
                  <Flex justify="space-between" gap={10} wrap>
                    <Typography.Text strong>{comment.username || "-"}</Typography.Text>
                    <Typography.Text type="secondary">
                      {formatCompact(comment.like_count)} likes · {comment.content_id ? `Content #${comment.content_id}` : "Content unavailable"}
                    </Typography.Text>
                  </Flex>
                  <Typography.Paragraph ellipsis={{ rows: 3, expandable: true }}>
                    {comment.text || "No comment text."}
                  </Typography.Paragraph>
                  <Space size={6} wrap>
                    {comment.sentiment ? <Tag color={commentSentimentColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
                    {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
                    {comment.commented_at ? <Tag>{formatDateTime(comment.commented_at)}</Tag> : null}
                  </Space>
                </div>
              </List.Item>
            )}
          />
          {(comments?.total_items ?? 0) > (comments?.page_size ?? 10) ? (
            <Flex className="si-comment-pagination" justify="flex-end">
              <Pagination
                current={page}
                pageSize={comments?.page_size ?? 10}
                showSizeChanger={false}
                size="small"
                total={comments?.total_items ?? 0}
                onChange={onPageChange}
              />
            </Flex>
          ) : null}
        </>
      ) : null}
    </PortalModal>
  );
}

function IssueGeographicTab({
  detail,
  error,
  geographic,
  issue,
  loading,
  onOpenContent,
  platform,
}: {
  detail: SocialIssueDetail | null;
  error: string | null;
  geographic: PortalIssueGeographicResponse | null;
  issue: SocialIssueListItem;
  loading: boolean;
  onOpenContent: (content: SocialIssueContentItem) => void;
  platform: PlatformName;
}) {
  const [selectedLocationName, setSelectedLocationName] = useState<string | null>(null);
  const locations = geographic?.locations ?? [];
  const selectedLocation = locations.find((location) => location.name === selectedLocationName) ?? locations[0] ?? null;
  const selectedContentIds = new Set(selectedLocation?.content_ids ?? []);
  const evidence = selectedLocation
    ? (detail?.contents ?? []).filter((content) => selectedContentIds.has(content.content_id))
    : detail?.contents ?? [];

  useEffect(() => {
    setSelectedLocationName(null);
  }, [issue.id]);

  return (
    <Space direction="vertical" size={16} className="full-width">
      {loading ? <Skeleton active paragraph={{ rows: 5 }} /> : null}
      {error ? <Alert type="warning" showIcon message={error} /> : null}

      <Row gutter={[10, 10]}>
        {geographic?.primary_location ? (
          <Col xs={24} sm={12}>
            <MetricBlock label="Primary Location" value={geographic.primary_location} />
          </Col>
        ) : null}
        <Col xs={24} sm={12}>
          <MetricBlock label="Detected Locations" value={formatCompact(locations.length)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock
            label="Geolocated Contents"
            value={`${formatCompact(geographic?.geolocated_contents ?? 0)} / ${formatCompact(
              geographic?.total_issue_contents ?? issue.content_count,
            )}`}
          />
        </Col>
        {locations[0] ? (
          <Col xs={24} sm={12}>
            <MetricBlock label="Top Location" value={`${locations[0].name} · ${formatPercent(locations[0].content_percentage)}`} />
          </Col>
        ) : null}
      </Row>

      {!loading && !error && !locations.length ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No geographic data is available for this issue." />
      ) : null}

      {locations.length ? (
        <Card className="si-subpanel" title="Issue Locations">
          <IssueGeoMap
            locations={locations}
            selectedLocationName={selectedLocation?.name ?? null}
            onSelectLocation={(location) => setSelectedLocationName(location.name)}
          />
          <Typography.Paragraph className="si-scope-note">
            Sentiment shown here describes analyzed comments from contents associated with each location, not audience residence.
          </Typography.Paragraph>
        </Card>
      ) : null}

      {locations.length ? (
        <Card className="si-subpanel" title="Location Breakdown">
          <List
            className="si-issue-location-list"
            dataSource={locations}
            renderItem={(location) => (
              <List.Item
                className={`si-issue-location-row${selectedLocation?.name === location.name ? " is-selected" : ""}`}
                onClick={() => setSelectedLocationName(location.name)}
              >
                <div>
                  <Typography.Text strong>{location.name}</Typography.Text>
                  <Typography.Text type="secondary">
                    {formatCompact(location.content_count)} contents · {formatPercent(location.content_percentage)}
                  </Typography.Text>
                  {location.analyzed_comments ? (
                    <Typography.Text type="secondary">
                      {formatCompact(location.analyzed_comments)} analyzed comments
                    </Typography.Text>
                  ) : null}
                </div>
                <Button size="small" type="link" onClick={() => setSelectedLocationName(location.name)}>
                  View Related Evidence
                </Button>
              </List.Item>
            )}
          />
        </Card>
      ) : null}

      <Card className="si-subpanel" title={selectedLocation ? `Content Evidence · ${selectedLocation.name}` : "Content Evidence"}>
        <List
          dataSource={evidence}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No related evidence is available." /> }}
          renderItem={(content) => (
            <List.Item className="si-evidence-row" onClick={() => onOpenContent(content)}>
              <EvidenceThumbnail content={content} platform={platform} />
              <div>
                <Typography.Text className="platform">{content.author_username || "Source account unavailable"}</Typography.Text>
                <Typography.Paragraph ellipsis={{ rows: 2 }}>{content.caption || "No caption available."}</Typography.Paragraph>
                <Typography.Text type="secondary">{formatDateTime(content.published_at)} · {content.location || issueLocation(issue)}</Typography.Text>
              </div>
              <Button type="text" icon={<ArrowRightOutlined />} />
            </List.Item>
          )}
        />
      </Card>
    </Space>
  );
}

function IssueGeoMap({
  locations,
  onSelectLocation,
  selectedLocationName,
}: {
  locations: PortalIssueGeographicLocation[];
  onSelectLocation: (location: PortalIssueGeographicLocation) => void;
  selectedLocationName: string | null;
}) {
  const firstLocation = locations[0];
  if (!firstLocation) {
    return null;
  }
  const center: [number, number] = [firstLocation.latitude, firstLocation.longitude];

  return (
    <div className="si-issue-geo-map">
      <MapContainer
        center={center}
        className="si-issue-leaflet-map"
        maxZoom={13}
        minZoom={4}
        scrollWheelZoom
        zoom={8}
        attributionControl={false}
      >
        <TileLayer
          attribution={LEAFLET_TILE_ATTRIBUTION}
          maxZoom={LEAFLET_TILE_MAX_ZOOM}
          subdomains={LEAFLET_TILE_SUBDOMAINS}
          url={LEAFLET_TILE_URL}
        />
        <IssueGeoFitBounds locations={locations} />
        {locations.map((location, index) => {
          const selected = location.name === selectedLocationName;
          return (
            <CircleMarker
              center={[location.latitude, location.longitude]}
              eventHandlers={{
                click: () => onSelectLocation(location),
              }}
              key={`${location.name}-${location.latitude}-${location.longitude}`}
              pathOptions={{
                color: selected ? "#dc2626" : index === 0 ? "#1d4ed8" : "#0f766e",
                fillColor: selected ? "#fb923c" : index === 0 ? "#3b82f6" : "#14b8a6",
                fillOpacity: selected ? 0.72 : 0.42,
                opacity: selected ? 0.98 : 0.78,
                weight: selected ? 2.5 : 1.5,
              }}
              radius={issueGeoMarkerRadius(location.content_count)}
            >
              <LeafletTooltip direction="top" offset={[0, -4]} opacity={0.95}>
                <strong>{location.name}</strong>
                <br />
                {formatCompact(location.content_count)} related contents
              </LeafletTooltip>
              <Popup>
                <div className="portal-geo-map-popup">
                  <Typography.Text strong>{location.name}</Typography.Text>
                  <Typography.Text>{formatCompact(location.content_count)} related contents</Typography.Text>
                  <Typography.Text type="secondary">{formatPercent(location.content_percentage)} of issue contents</Typography.Text>
                  {location.analyzed_comments ? (
                    <>
                      <Typography.Text>{formatCompact(location.analyzed_comments)} analyzed comments</Typography.Text>
                      <Typography.Text type="secondary">
                        {formatPercent(location.negative_sentiment_percentage)} negative sentiment among analyzed comments from contents associated with {location.name}
                      </Typography.Text>
                    </>
                  ) : null}
                  {location.dominant_emotion ? <Tag>{`Dominant Emotion: ${location.dominant_emotion}`}</Tag> : null}
                  <Button size="small" type="link" onClick={() => onSelectLocation(location)}>
                    View Related Evidence
                  </Button>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}

function IssueGeoFitBounds({ locations }: { locations: PortalIssueGeographicLocation[] }) {
  const map = useMap();

  useEffect(() => {
    const bounds = locations.map((location) => [location.latitude, location.longitude] as [number, number]);
    if (bounds.length === 1) {
      map.setView(bounds[0], 9);
      return;
    }
    if (bounds.length > 1) {
      map.fitBounds(bounds, { maxZoom: 10, padding: [22, 22] });
    }
  }, [locations, map]);

  return null;
}

function issueGeoMarkerRadius(contentCount: number) {
  return Math.max(8, Math.min(28, Math.sqrt(Math.max(contentCount, 1)) * 5));
}

function ContentDrawer({
  content,
  onClose,
}: {
  content: { id: number; platform: string; initialTab?: ContentDrawerTab } | null;
  onClose: () => void;
}) {
  const [activeTab, setActiveTab] = useState<ContentDrawerTab>("overview");
  const [detail, setDetail] = useState<SocialContentManagementDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [comments, setComments] = useState<PortalContentCommentResponse | null>(null);
  const [commentsLoading, setCommentsLoading] = useState(false);
  const [commentsError, setCommentsError] = useState<string | null>(null);
  const [commentsPage, setCommentsPage] = useState(1);
  const [commentsClusterLabel, setCommentsClusterLabel] = useState<number | null>(null);
  const [analysis, setAnalysis] = useState<SocialContentCommentAnalysis | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [selectedClusterLabel, setSelectedClusterLabel] = useState<number | null>(null);
  const [clusterDetailLabel, setClusterDetailLabel] = useState<number | null>(null);
  const commentPageSize = 10;

  useEffect(() => {
    if (!content) {
      setActiveTab("overview");
      setDetail(null);
      setError(null);
      setComments(null);
      setCommentsError(null);
      setCommentsClusterLabel(null);
      setCommentsPage(1);
      setAnalysis(null);
      setAnalysisError(null);
      setSelectedClusterLabel(null);
      setClusterDetailLabel(null);
      return;
    }
    let cancelled = false;
    setActiveTab(content.initialTab ?? "overview");
    setComments(null);
    setCommentsError(null);
    setCommentsClusterLabel(null);
    setCommentsPage(1);
    setAnalysis(null);
    setAnalysisError(null);
    setSelectedClusterLabel(null);
    setClusterDetailLabel(null);
    setLoading(true);
    setError(null);
    getManagedSocialContentDetail(content.id, content.platform)
      .then((response) => {
        if (!cancelled) {
          setDetail(response);
        }
      })
      .catch((contentError) => {
        if (!cancelled) {
          setError(contentError instanceof Error ? contentError.message : "Content detail gagal dimuat.");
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
  }, [content]);

  useEffect(() => {
    if (!content || activeTab !== "comments") {
      return;
    }
    let cancelled = false;
    setCommentsLoading(true);
    setCommentsError(null);
    listManagedSocialContentComments(content.id, content.platform, {
      page: commentsPage,
      page_size: commentPageSize,
      cluster_label: commentsClusterLabel,
    })
      .then((response) => {
        if (!cancelled) {
          setComments(response);
        }
      })
      .catch((commentError) => {
        if (!cancelled) {
          setCommentsError(commentError instanceof Error ? commentError.message : "Komentar konten gagal dimuat.");
          setComments(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setCommentsLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeTab, content, commentsClusterLabel, commentsPage]);

  useEffect(() => {
    if (!content || activeTab !== "conversation") {
      return;
    }
    let cancelled = false;
    setAnalysisLoading(true);
    setAnalysisError(null);
    getManagedSocialContentCommentAnalysis(content.id, content.platform)
      .then((response) => {
        if (!cancelled) {
          setAnalysis(response);
        }
      })
      .catch((commentError) => {
        if (!cancelled) {
          setAnalysisError(commentError instanceof Error ? commentError.message : "Analisis komentar gagal dimuat.");
          setAnalysis(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setAnalysisLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeTab, content]);

  const clusterDetail = analysis?.cluster_groups.find((group) => group.cluster_label === clusterDetailLabel) ?? null;

  function openClusterDetail(clusterLabel: number) {
    setSelectedClusterLabel(clusterLabel);
    setClusterDetailLabel(clusterLabel);
  }

  function openClusterMembers(clusterLabel: number | null) {
    setClusterDetailLabel(null);
    setCommentsClusterLabel(clusterLabel);
    setCommentsPage(1);
    setActiveTab("comments");
  }

  function clearClusterSelection() {
    setSelectedClusterLabel(null);
    setClusterDetailLabel(null);
  }

  return (
    <PortalDrawer className="si-drawer" width={620} title="Content Drawer" open={Boolean(content)} onClose={onClose} destroyOnClose>
      {loading ? <Skeleton active paragraph={{ rows: 8 }} /> : null}
      {error ? <Alert type="warning" showIcon message={error} /> : null}
      {detail ? (
        <Space direction="vertical" size={16} className="full-width">
          <div className="si-drawer-hero">
            <Typography.Text className="platform">{detail.platform.toUpperCase()} · {detail.author_username || "Unknown account"}</Typography.Text>
            <Typography.Paragraph className="si-content-detail-caption">
              {detail.caption || "No caption available."}
            </Typography.Paragraph>
            <Typography.Text type="secondary">{formatDateTime(detail.published_at)}</Typography.Text>
          </div>
          <Segmented
            block
            value={activeTab}
            onChange={(value) => setActiveTab(value as ContentDrawerTab)}
            options={[
              { label: "Overview", value: "overview" },
              { label: "Comments", value: "comments" },
              { label: "Conversation", value: "conversation" },
            ]}
          />
          {activeTab === "overview" ? (
            <ContentOverviewPanel
              detail={detail}
              onOpenComments={() => openClusterMembers(null)}
              onOpenConversation={() => setActiveTab("conversation")}
            />
          ) : null}
          {activeTab === "comments" ? (
            <ContentCommentsPanel
              comments={comments}
              clusterLabel={commentsClusterLabel}
              error={commentsError}
              loading={commentsLoading}
              onClearCluster={() => openClusterMembers(null)}
              onPageChange={setCommentsPage}
            />
          ) : null}
          {activeTab === "conversation" ? (
            <ContentConversationPanel
              analysis={analysis}
              content={content}
              error={analysisError}
              loading={analysisLoading}
              selectedClusterLabel={selectedClusterLabel}
              onClearClusterSelection={clearClusterSelection}
              onOpenCluster={openClusterDetail}
              onOpenClusterMembers={openClusterMembers}
            />
          ) : null}
        </Space>
      ) : null}
      <CommentClusterDetailModal
        group={clusterDetail}
        groups={analysis?.cluster_groups ?? []}
        selectedClusterLabel={clusterDetailLabel}
        onClose={() => setClusterDetailLabel(null)}
        onOpenMembers={openClusterMembers}
        onSelectCluster={openClusterDetail}
      />
    </PortalDrawer>
  );
}

function ContentOverviewPanel({
  detail,
  onOpenComments,
  onOpenConversation,
}: {
  detail: SocialContentManagementDetail;
  onOpenComments: () => void;
  onOpenConversation: () => void;
}) {
  return (
    <Space direction="vertical" size={16} className="full-width">
      <ContentMediaPreview detail={detail} />
      <Descriptions className="si-descriptions" size="small" column={1} bordered>
        <Descriptions.Item label="Associated Issue">{detail.issue_name || "-"}</Descriptions.Item>
        <Descriptions.Item label="Flag Topic">{detail.primary_topic || "-"}</Descriptions.Item>
        <Descriptions.Item label="Sub Topic">{detail.subtopic || "-"}</Descriptions.Item>
        <Descriptions.Item label="Location">{detail.location || "-"}</Descriptions.Item>
        <Descriptions.Item label="Entity">{detail.main_entity || "-"}</Descriptions.Item>
        <Descriptions.Item label="Source URL">
          <a href={detail.content_url} target="_blank" rel="noreferrer">
            Open source
          </a>
        </Descriptions.Item>
      </Descriptions>
      <Row gutter={[10, 10]}>
        <Col xs={24} sm={12}>
          <MetricBlock label="Views" value={formatCompact(detail.view_count)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Likes / Reactions" value={formatCompact(detail.like_count)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Reported Comments" value={formatCompact(detail.comment_count)} />
        </Col>
        <Col xs={24} sm={12}>
          <MetricBlock label="Analyzed Comments" value="Open Conversation" />
        </Col>
      </Row>
      <Card className="si-subpanel">
        <Flex gap={10} wrap justify="space-between" align="center">
          <Typography.Text type="secondary">
            Explore fetched comments and audience conversation patterns for this content.
          </Typography.Text>
          <Space wrap>
            <Button onClick={onOpenComments}>View Comments</Button>
            <Button type="primary" onClick={onOpenConversation}>
              Analyze Conversation
            </Button>
          </Space>
        </Flex>
      </Card>
    </Space>
  );
}

function ContentCommentsPanel({
  comments,
  clusterLabel,
  error,
  loading,
  onClearCluster,
  onPageChange,
}: {
  comments: PortalContentCommentResponse | null;
  clusterLabel: number | null;
  error: string | null;
  loading: boolean;
  onClearCluster: () => void;
  onPageChange: (page: number) => void;
}) {
  return (
    <Space direction="vertical" size={14} className="full-width">
      {error ? <Alert type="warning" showIcon message={error} /> : null}
      <Card
        className="si-subpanel"
        title={clusterLabel === null ? "Latest Comments" : `${commentClusterLabel(clusterLabel)} Members`}
        extra={
          clusterLabel === null ? null : (
            <Button size="small" onClick={onClearCluster}>
              Show all
            </Button>
          )
        }
      >
        {loading ? <Skeleton active paragraph={{ rows: 5 }} /> : null}
        {!loading ? (
          <List
            className="si-comment-list"
            dataSource={comments?.items ?? []}
            locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No comments available." /> }}
            renderItem={(comment) => (
              <List.Item className="si-comment-item">
                <div className="si-comment-card">
                  <Flex justify="space-between" gap={10} wrap>
                    <Typography.Text strong>{comment.username || "-"}</Typography.Text>
                    <Typography.Text type="secondary">
                      {formatCompact(comment.like_count)} likes
                    </Typography.Text>
                  </Flex>
                  <Typography.Paragraph ellipsis={{ rows: 3, expandable: true }}>
                    {comment.text || "No comment text."}
                  </Typography.Paragraph>
                  <Flex justify="space-between" align="center" gap={8} wrap>
                    <Space size={6} wrap>
                      {comment.sentiment ? <Tag color={commentSentimentColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
                      {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
                    </Space>
                    <Typography.Text type="secondary">{formatDateTime(comment.commented_at || null)}</Typography.Text>
                  </Flex>
                </div>
              </List.Item>
            )}
          />
        ) : null}
        {!loading && comments && comments.total_items > comments.page_size ? (
          <Flex justify="flex-end" className="si-comment-pagination">
            <Pagination
              current={comments.page}
              pageSize={comments.page_size}
              showSizeChanger={false}
              size="small"
              total={comments.total_items}
              onChange={onPageChange}
            />
          </Flex>
        ) : null}
      </Card>
    </Space>
  );
}

function ContentConversationPanel({
  analysis,
  content,
  error,
  loading,
  selectedClusterLabel,
  onClearClusterSelection,
  onOpenCluster,
  onOpenClusterMembers,
}: {
  analysis: SocialContentCommentAnalysis | null;
  content: { id: number; platform: string } | null;
  error: string | null;
  loading: boolean;
  selectedClusterLabel: number | null;
  onClearClusterSelection: () => void;
  onOpenCluster: (clusterLabel: number) => void;
  onOpenClusterMembers: (clusterLabel: number | null) => void;
}) {
  const [clusterColorMode, setClusterColorMode] = useState<CommentClusterColorMode>("cluster");
  const points = normalizeCommentClusterPoints(analysis?.clusters ?? []);

  if (loading) {
    return <Skeleton active paragraph={{ rows: 8 }} />;
  }

  if (error) {
    return <Alert type="warning" showIcon message={error} />;
  }

  if (!analysis) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Conversation analysis belum tersedia." />;
  }

  return (
    <Space direction="vertical" size={14} className="full-width">
      <Row gutter={[10, 10]}>
        <Col xs={24} sm={8}>
          <MetricBlock label="Analyzed" value={formatCompact(analysis.analyzed_comments)} />
        </Col>
        <Col xs={24} sm={8}>
          <MetricBlock label="Clusters" value={formatNumber(analysis.cluster_summary.cluster_count)} />
        </Col>
        <Col xs={24} sm={8}>
          <MetricBlock label="Unclustered" value={formatPercent(analysis.cluster_summary.unclustered_percentage)} />
        </Col>
      </Row>

      <Card className="si-subpanel" title="Audience Pulse">
        <Row gutter={[12, 12]}>
          <Col xs={24} sm={12}>
            <MiniDistribution title="Sentiment" items={analysis.sentiment_distribution} />
          </Col>
          <Col xs={24} sm={12}>
            <MiniDistribution title="Emotion" items={analysis.emotion_distribution} />
          </Col>
        </Row>
      </Card>

      <Card className="si-subpanel" title="Comment Word Cloud">
        <CommentWordCloud contentId={content?.id ?? null} platform={content?.platform ?? "instagram"} />
      </Card>

      <Card className="si-subpanel" title="Conversation Map">
        {points.length ? (
          <Flex vertical gap={12}>
            <Flex className="si-comment-map-toolbar" justify="space-between" align="center" gap={10} wrap>
              <Space size={4} wrap>
                <Tag>{analysis.cluster_summary.cluster_count} clusters</Tag>
                <Tag color="success">{formatCompact(analysis.cluster_summary.clustered_comments)} clustered</Tag>
                <Tag color="default">
                  {formatCompact(analysis.cluster_summary.unclustered_comments)} unclustered ·{" "}
                  {formatPercent(analysis.cluster_summary.unclustered_percentage)}
                </Tag>
              </Space>
              <Space size={8} wrap>
                {selectedClusterLabel !== null ? (
                  <Button size="small" onClick={onClearClusterSelection}>
                    Clear selection
                  </Button>
                ) : null}
                <Typography.Text type="secondary">Color by</Typography.Text>
                <Select<CommentClusterColorMode>
                  aria-label="Color comments by"
                  size="small"
                  value={clusterColorMode}
                  style={{ width: 132 }}
                  options={[
                    { label: "Cluster", value: "cluster" },
                    { label: "Sentiment", value: "sentiment" },
                    { label: "Emotion", value: "emotion" },
                  ]}
                  onChange={(value) => setClusterColorMode(value)}
                />
              </Space>
            </Flex>
            <div className="si-comment-scatter">
              {points.map((point) => (
                <Tooltip
                  key={point.comment_id}
                  overlayClassName="si-comment-scatter-tooltip"
                  title={commentScatterTooltip(point)}
                >
                  <span
                    aria-label={`comment cluster point ${point.comment_id}`}
                    className={`si-comment-scatter-point${
                      selectedClusterLabel !== null && selectedClusterLabel !== point.cluster_label ? " is-muted" : ""
                    }${selectedClusterLabel === point.cluster_label ? " is-selected" : ""}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => {
                      if (point.cluster_label === -1) {
                        onOpenClusterMembers(-1);
                        return;
                      }
                      onOpenCluster(point.cluster_label);
                    }}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        if (point.cluster_label === -1) {
                          onOpenClusterMembers(-1);
                          return;
                        }
                        onOpenCluster(point.cluster_label);
                      }
                    }}
                    style={{
                      backgroundColor: commentScatterPointColor(point, clusterColorMode),
                      left: point.left,
                      top: point.top,
                    }}
                  />
                </Tooltip>
              ))}
            </div>
          </Flex>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No cluster map available." />
        )}
      </Card>

      <Card className="si-subpanel" title="Top Conversation Groups">
        <List
          className="si-cluster-group-list"
          dataSource={analysis.cluster_groups.slice(0, 4)}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No conversation groups available." /> }}
          renderItem={(group) => (
            <List.Item className="si-cluster-group-item">
              <div
                className={`si-cluster-group-card${selectedClusterLabel === group.cluster_label ? " is-selected" : ""}`}
                role="button"
                tabIndex={0}
                onClick={() => onOpenCluster(group.cluster_label)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    onOpenCluster(group.cluster_label);
                  }
                }}
              >
                <Flex justify="space-between" align="start" gap={10} wrap>
                  <Typography.Text strong>{group.name}</Typography.Text>
                  <Typography.Text type="secondary">
                    {formatCompact(group.comment_count)} · {formatPercent(group.percentage)}
                  </Typography.Text>
                </Flex>
                <Typography.Paragraph ellipsis={{ rows: 2 }}>
                  {group.representative_comments[0]?.comment || "No representative comment yet."}
                </Typography.Paragraph>
                <Space size={6} wrap>
                  {group.dominant_sentiment ? (
                    <Tag color={commentSentimentColor(group.dominant_sentiment)}>{group.dominant_sentiment}</Tag>
                  ) : null}
                  {group.dominant_emotion ? <Tag>{group.dominant_emotion}</Tag> : null}
                  <Button size="small" type="link" onClick={(event) => {
                    event.stopPropagation();
                    onOpenClusterMembers(group.cluster_label);
                  }}>
                    View members
                  </Button>
                </Space>
              </div>
            </List.Item>
          )}
        />
      </Card>

      <Card className="si-subpanel" title="Top Comments">
        <List
          className="si-comment-list compact"
          dataSource={analysis.top_comments.slice(0, 4)}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No top comments available." /> }}
          renderItem={(comment) => (
            <List.Item className="si-comment-item">
              <div className="si-comment-card">
                <Flex justify="space-between" gap={10} wrap>
                  <Typography.Text strong>{comment.username || "-"}</Typography.Text>
                  <Typography.Text type="secondary">{formatCompact(comment.like_count)} likes</Typography.Text>
                </Flex>
                <Typography.Paragraph ellipsis={{ rows: 2 }}>{comment.comment_text || "No comment text."}</Typography.Paragraph>
                <Space size={6} wrap>
                  {comment.sentiment ? <Tag color={commentSentimentColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
                  {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
                </Space>
              </div>
            </List.Item>
          )}
        />
      </Card>
    </Space>
  );
}

function CommentClusterDetailModal({
  group,
  groups,
  selectedClusterLabel,
  onClose,
  onOpenMembers,
  onSelectCluster,
}: {
  group: SocialContentCommentClusterGroup | null;
  groups: SocialContentCommentClusterGroup[];
  selectedClusterLabel: number | null;
  onClose: () => void;
  onOpenMembers: (clusterLabel: number) => void;
  onSelectCluster: (clusterLabel: number) => void;
}) {
  return (
    <PortalModal
      className="si-comment-cluster-modal"
      footer={null}
      open={Boolean(group)}
      title={group?.name || "Conversation Group"}
      width="min(880px, 96vw)"
      onCancel={onClose}
    >
      {group ? (
        <div className="si-comment-cluster-modal-body">
          <aside className="si-comment-cluster-nav">
            {groups.map((item) => (
              <div
                className={`si-comment-cluster-nav-item${selectedClusterLabel === item.cluster_label ? " is-selected" : ""}`}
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
                <strong>{item.name}</strong>
                <small>{formatCompact(item.comment_count)} comments</small>
              </div>
            ))}
          </aside>
          <section className="si-comment-cluster-detail">
            <Flex justify="space-between" align="start" gap={12} wrap>
              <div>
                <Typography.Text type="secondary">Conversation group</Typography.Text>
                <Typography.Title level={4}>{group.name}</Typography.Title>
              </div>
              <Button onClick={() => {
                onClose();
                onOpenMembers(group.cluster_label);
              }}>
                View all members
              </Button>
            </Flex>
            <Row gutter={[12, 12]}>
              <Col xs={24} sm={12}>
                <MiniDistribution title="Sentiment" items={distributionRecordItems(group.sentiment_distribution, group.comment_count)} />
              </Col>
              <Col xs={24} sm={12}>
                <MiniDistribution title="Emotion" items={distributionRecordItems(group.emotion_distribution, group.comment_count)} />
              </Col>
            </Row>
            <Card className="si-subpanel" title="Representative Comments">
              <List
                className="si-comment-list compact"
                dataSource={group.representative_comments}
                renderItem={(comment) => (
                  <List.Item className="si-comment-item">
                    <div className="si-comment-card">
                      <Flex justify="space-between" gap={10} wrap>
                        <Typography.Text strong>{comment.username || "-"}</Typography.Text>
                        <Typography.Text type="secondary">{formatCompact(comment.like_count)} likes</Typography.Text>
                      </Flex>
                      <Typography.Paragraph ellipsis={{ rows: 3, expandable: true }}>
                        {comment.comment || "No comment text."}
                      </Typography.Paragraph>
                      <Space size={6} wrap>
                        {comment.sentiment ? <Tag color={commentSentimentColor(comment.sentiment)}>{comment.sentiment}</Tag> : null}
                        {comment.emotion ? <Tag>{comment.emotion}</Tag> : null}
                      </Space>
                    </div>
                  </List.Item>
                )}
              />
            </Card>
          </section>
        </div>
      ) : null}
    </PortalModal>
  );
}

function CommentWordCloud({ contentId, platform }: { contentId: number | null; platform: string }) {
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [empty, setEmpty] = useState(false);

  useEffect(() => {
    if (!contentId) {
      setImageUrl(null);
      setError(null);
      setEmpty(true);
      return;
    }

    let cancelled = false;
    let objectUrl: string | null = null;
    setLoading(true);
    setError(null);
    setEmpty(false);
    setImageUrl(null);

    getManagedSocialContentCommentWordCloudSvg(contentId, platform)
      .then((blob) => {
        if (cancelled) {
          return;
        }
        if (!blob || blob.size === 0) {
          setEmpty(true);
          return;
        }
        objectUrl = URL.createObjectURL(blob);
        setImageUrl(objectUrl);
      })
      .catch((wordCloudError) => {
        if (!cancelled) {
          setError(wordCloudError instanceof Error ? wordCloudError.message : "Word cloud gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [contentId, platform]);

  if (loading) {
    return (
      <div className="si-comment-word-cloud">
        <Skeleton active paragraph={{ rows: 3 }} />
      </div>
    );
  }

  if (error) {
    return <Alert type="warning" showIcon message={error} />;
  }

  if (empty || !imageUrl) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada kata dominan." />;
  }

  return (
    <div className="si-comment-word-cloud">
      <img alt="Comment word cloud" src={imageUrl} />
    </div>
  );
}

function IssueCommentWordCloud({ issueId, platform }: { issueId: number; platform: string }) {
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [empty, setEmpty] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setLoading(true);
    setError(null);
    setEmpty(false);
    setImageUrl(null);

    getSocialIssueCommentWordCloudSvg(issueId, platform)
      .then((blob) => {
        if (cancelled) {
          return;
        }
        if (!blob || blob.size === 0) {
          setEmpty(true);
          return;
        }
        objectUrl = URL.createObjectURL(blob);
        setImageUrl(objectUrl);
      })
      .catch((wordCloudError) => {
        if (!cancelled) {
          setError(wordCloudError instanceof Error ? wordCloudError.message : "Word cloud gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [issueId, platform]);

  if (loading) {
    return (
      <div className="si-comment-word-cloud">
        <Skeleton active paragraph={{ rows: 3 }} />
      </div>
    );
  }

  if (error) {
    return <Alert type="warning" showIcon message={error} />;
  }

  if (empty || !imageUrl) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada kata dominan." />;
  }

  return (
    <div className="si-comment-word-cloud">
      <img alt="Issue comment word cloud" src={imageUrl} />
    </div>
  );
}

function MiniDistribution({ title, items }: { title: string; items: SocialContentCommentDistributionItem[] }) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={`No ${title.toLowerCase()} data.`} />;
  }

  return (
    <div className="si-mini-distribution">
      <Typography.Text strong>{title}</Typography.Text>
      {items.slice(0, 5).map((item, index) => (
        <div className="si-mini-distribution-row" key={item.label}>
          <Flex justify="space-between" gap={10}>
            <Tag color={commentSentimentColor(item.label)}>{item.label}</Tag>
            <Typography.Text type="secondary">
              {formatCompact(item.count)} · {formatPercent(item.percentage)}
            </Typography.Text>
          </Flex>
          <span className="si-mini-distribution-track">
            <span
              className="si-mini-distribution-fill"
              style={{
                backgroundColor: distributionColor(item.label, index),
                width: `${Math.min(Math.max(item.percentage, 0), 100)}%`,
              }}
            />
          </span>
        </div>
      ))}
    </div>
  );
}

function issueSentimentTrendOption(items: PortalIssueAudienceResponse["sentiment_trend"], mode: IssueTrendMode) {
  const suffix = mode === "share" ? "%" : "";
  return {
    color: ["#16a34a", "#dc2626", "#64748b"],
    grid: { bottom: 30, left: 38, right: 12, top: 36 },
    legend: { top: 0, textStyle: { fontSize: 11 } },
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

function commentSentimentColor(label: string | null | undefined) {
  if (!label) {
    return "default";
  }
  return COMMENT_SENTIMENT_COLORS[label.toUpperCase()] ?? "blue";
}

function distributionColor(label: string, index: number) {
  const tone = commentSentimentColor(label);
  if (tone === "green") {
    return "#16a34a";
  }
  if (tone === "red") {
    return "#dc2626";
  }
  if (tone === "default") {
    return "#64748b";
  }
  return COMMENT_CLUSTER_COLORS[index % COMMENT_CLUSTER_COLORS.length];
}

function commentClusterLabel(clusterLabel: number) {
  return clusterLabel === -1 ? "Unclustered" : `Cluster ${clusterLabel + 1}`;
}

function commentClusterColor(clusterLabel: number) {
  return clusterLabel === -1 ? "#94a3b8" : COMMENT_CLUSTER_COLORS[Math.abs(clusterLabel) % COMMENT_CLUSTER_COLORS.length];
}

function commentScatterPointColor(
  point: SocialContentCommentAnalysisClusterPoint,
  colorMode: CommentClusterColorMode,
) {
  if (colorMode === "sentiment") {
    return COMMENT_SCATTER_SENTIMENT_COLORS[normalizeCommentSignal(point.sentiment)] ?? "#3157d5";
  }
  if (colorMode === "emotion") {
    return COMMENT_SCATTER_EMOTION_COLORS[normalizeCommentSignal(point.emotion)] ?? "#3157d5";
  }
  return commentClusterColor(point.cluster_label);
}

function commentScatterTooltip(point: SocialContentCommentAnalysisClusterPoint) {
  return (
    <div className="si-comment-scatter-tooltip-content">
      <Typography.Text className="si-comment-scatter-tooltip-comment">
        {point.comment || "No comment text."}
      </Typography.Text>
      <Typography.Text className="si-comment-scatter-tooltip-meta">
        {point.username || "-"} | {point.sentiment || "-"} | {point.emotion || "-"} |{" "}
        {commentClusterLabel(point.cluster_label)}
      </Typography.Text>
    </div>
  );
}

function normalizeCommentSignal(value: string | null | undefined) {
  return (value ?? "").trim().toUpperCase();
}

function normalizeCommentClusterPoints(points: SocialContentCommentAnalysisClusterPoint[]) {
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
    left: `${8 + ((point.x - minX) / spanX) * 84}%`,
    top: `${8 + ((maxY - point.y) / spanY) * 84}%`,
  }));
}

function distributionTotal(distribution: Record<string, number>) {
  return Object.values(distribution).reduce((total, count) => total + count, 0);
}

function distributionRecordItems(distribution: Record<string, number>, denominator: number) {
  return Object.entries(distribution)
    .map(([label, count]) => ({
      count,
      label,
      percentage: denominator > 0 ? (count / denominator) * 100 : 0,
    }))
    .sort((left, right) => right.count - left.count);
}

function ContentMediaPreview({ detail }: { detail: SocialContentManagementDetail }) {
  if (!detail.media_url) {
    return null;
  }

  const mediaUrl = contentMediaDisplayUrl(detail.id, detail.platform);

  return (
    <div className="si-content-media-preview">
      {isVideoMedia(detail.media_type, detail.content_type, detail.media_url) ? (
        <video controls playsInline preload="metadata" src={mediaUrl} />
      ) : (
        <img alt={detail.caption || "Content media"} loading="lazy" src={mediaUrl} />
      )}
    </div>
  );
}

function isVideoMedia(
  mediaType: string | null | undefined,
  contentType: string | null | undefined,
  mediaUrl?: string | null,
) {
  const mediaDescriptor = `${mediaType || ""} ${contentType || ""}`.toLowerCase();
  return mediaDescriptor.includes("video") || /\.(mp4|webm|mov)(\?|$)/i.test(mediaUrl || "");
}

function RegionInsightDrawer({
  geoRegionLevel,
  onClose,
  onOpenContent,
  onOpenIssue,
  open,
  platform,
  query,
  region,
}: {
  geoRegionLevel: GeoRegionLevel;
  onClose: () => void;
  onOpenContent: (content: OpenableContent) => void;
  onOpenIssue: (issue: SocialIssueListItem) => void;
  open: boolean;
  platform: string;
  query: AnalyticsQuery;
  region: GeoRegionItem | null;
}) {
  const [relatedIssues, setRelatedIssues] = useState<GeoRegionIssuesResponse | null>(null);
  const [regionContents, setRegionContents] = useState<GeoContentsResponse | null>(null);
  const [issuesLoading, setIssuesLoading] = useState(false);
  const [contentsLoading, setContentsLoading] = useState(false);
  const [issuesError, setIssuesError] = useState<string | null>(null);
  const [contentsError, setContentsError] = useState<string | null>(null);
  const [activeRegionTab, setActiveRegionTab] = useState<RegionInsightTab>("issues");
  const [issuesExpanded, setIssuesExpanded] = useState(false);
  const [contentsExpanded, setContentsExpanded] = useState(false);
  const [issuesPage, setIssuesPage] = useState(1);
  const [contentsPage, setContentsPage] = useState(1);
  const dateWindow = useMemo(() => buildDateWindow(query), [query.dateRange]);
  const issuePageSize = issuesExpanded ? 10 : 5;
  const contentPageSize = contentsExpanded ? 10 : 5;
  const growth = region?.growth;
  const growthValue = growth?.available && growth.growth_percent !== null && growth.growth_percent !== undefined
    ? `${formatPercent(growth.growth_percent)}`
    : growthUnavailableLabel();

  useEffect(() => {
    if (!open || !region) {
      setRelatedIssues(null);
      setRegionContents(null);
      setIssuesError(null);
      setContentsError(null);
      setIssuesLoading(false);
      setContentsLoading(false);
      setActiveRegionTab("issues");
      setIssuesExpanded(false);
      setContentsExpanded(false);
      setIssuesPage(1);
      setContentsPage(1);
      return;
    }
  }, [open, region]);

  useEffect(() => {
    if (!open || !region || activeRegionTab !== "issues") {
      return;
    }
    let cancelled = false;
    setIssuesLoading(true);
    setIssuesError(null);
    setRelatedIssues(null);
    getGeoIntelligenceRegionIssues({
      end_date: dateWindow.dateTo,
      issue_id: query.issueId ?? null,
      level: geoRegionLevel,
      page: issuesExpanded ? issuesPage : 1,
      page_size: issuePageSize,
      platform,
      primary_topic: query.topic || null,
      region_code: region.region_code,
      start_date: dateWindow.dateFrom,
    })
      .then((response) => {
        if (!cancelled) {
          setRelatedIssues(response);
        }
      })
      .catch((regionIssueError) => {
        if (!cancelled) {
          setIssuesError(regionIssueError instanceof Error ? regionIssueError.message : "Issue wilayah gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIssuesLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [
    activeRegionTab,
    dateWindow.dateFrom,
    dateWindow.dateTo,
    geoRegionLevel,
    issuePageSize,
    issuesExpanded,
    issuesPage,
    open,
    platform,
    query.issueId,
    query.topic,
    region,
  ]);

  useEffect(() => {
    if (!open || !region || activeRegionTab !== "contents") {
      return;
    }
    let cancelled = false;
    setContentsLoading(true);
    setContentsError(null);
    setRegionContents(null);
    getGeoIntelligenceContents({
      end_date: dateWindow.dateTo,
      issue_id: query.issueId ?? null,
      level: geoRegionLevel,
      page: contentsExpanded ? contentsPage : 1,
      page_size: contentPageSize,
      platform,
      primary_topic: query.topic || null,
      region_code: region.region_code,
      start_date: dateWindow.dateFrom,
    })
      .then((response) => {
        if (!cancelled) {
          setRegionContents(response);
        }
      })
      .catch((regionContentError) => {
        if (!cancelled) {
          setContentsError(regionContentError instanceof Error ? regionContentError.message : "Konten wilayah gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setContentsLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [
    activeRegionTab,
    contentPageSize,
    contentsExpanded,
    contentsPage,
    dateWindow.dateFrom,
    dateWindow.dateTo,
    geoRegionLevel,
    open,
    platform,
    query.issueId,
    query.topic,
    region,
  ]);

  return (
    <PortalDrawer className="si-drawer" width={500} title="Regional Insight" open={open} onClose={onClose} destroyOnClose>
      {region ? (
        <Space direction="vertical" size={16} className="full-width">
          <div className="si-drawer-hero">
            <Typography.Text className="eyebrow">Geographic Intelligence</Typography.Text>
            <Typography.Title level={2}>{region.region_name}</Typography.Title>
            <Typography.Paragraph type="secondary">Locations mentioned or associated with monitored content, not user residence.</Typography.Paragraph>
          </div>
          <Row gutter={[10, 10]}>
            <Col xs={24} sm={12}>
              <MetricBlock label="Geo-linked Contents" value={formatCompact(region.content_count)} />
            </Col>
            <Col xs={24} sm={12}>
              <MetricBlock label="Active Issues" value={formatNumber(region.issue_count)} />
            </Col>
            <Col xs={24} sm={12}>
              <MetricBlock label="Growth" value={growthValue} />
            </Col>
            <Col xs={24} sm={12}>
              <MetricBlock label="Matched" value={formatCompact(region.matched_count)} />
            </Col>
          </Row>
          <Segmented
            block
            value={activeRegionTab}
            onChange={(value) => {
              setActiveRegionTab(value as RegionInsightTab);
              setIssuesPage(1);
              setContentsPage(1);
            }}
            options={[
              { label: "Top Issues", value: "issues" },
              { label: "Top Contents", value: "contents" },
            ]}
          />
          {activeRegionTab === "issues" ? (
            <Card
              className="si-subpanel"
              title="Top Issues in Region"
              extra={
                region.issue_count > 5 ? (
                  <Button
                    size="small"
                    type="link"
                    onClick={() => {
                      setIssuesExpanded((current) => !current);
                      setIssuesPage(1);
                    }}
                  >
                    {issuesExpanded ? "Show top 5" : "View all"}
                  </Button>
                ) : null
              }
            >
              {issuesError ? <Alert type="warning" showIcon message={issuesError} /> : null}
              {issuesLoading ? <Skeleton active paragraph={{ rows: 4 }} /> : null}
              <List
                dataSource={issuesLoading ? [] : relatedIssues?.items ?? []}
                locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No issue is linked to this region in the selected date range." /> }}
                renderItem={(issue) => (
                  <List.Item className="si-region-issue-row" onClick={() => onOpenIssue(issue)}>
                    <div>
                      <Typography.Text strong>{issue.issue_name}</Typography.Text>
                      <Typography.Text type="secondary">
                        {formatCompact(issue.content_count)} contents · {lifecycleLabel(issue.status)}
                      </Typography.Text>
                    </div>
                    <Button
                      type="text"
                      icon={<ArrowRightOutlined />}
                      onClick={(event) => {
                        event.stopPropagation();
                        onOpenIssue(issue);
                      }}
                    />
                  </List.Item>
                )}
              />
              {issuesExpanded && relatedIssues && relatedIssues.total_items > relatedIssues.page_size ? (
                <Flex className="si-comment-pagination" justify="flex-end">
                  <Pagination
                    current={relatedIssues.page}
                    pageSize={relatedIssues.page_size}
                    showSizeChanger={false}
                    size="small"
                    total={relatedIssues.total_items}
                    onChange={setIssuesPage}
                  />
                </Flex>
              ) : null}
            </Card>
          ) : null}
          {activeRegionTab === "contents" ? (
            <Card
              className="si-subpanel"
              title="Top Contents in Region"
              extra={
                region.content_count > 5 ? (
                  <Button
                    size="small"
                    type="link"
                    onClick={() => {
                      setContentsExpanded((current) => !current);
                      setContentsPage(1);
                    }}
                  >
                    {contentsExpanded ? "Show top 5" : "View all"}
                  </Button>
                ) : null
              }
            >
              {contentsError ? <Alert type="warning" showIcon message={contentsError} /> : null}
              {contentsLoading ? <Skeleton active paragraph={{ rows: 4 }} /> : null}
              <List
                dataSource={contentsLoading ? [] : regionContents?.items ?? []}
                locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No content is linked to this region in the selected date range." /> }}
                renderItem={(content) => (
                  <List.Item className="si-region-content-row" onClick={() => onOpenContent(content)}>
                    <RegionContentThumbnail content={content} />
                    <div>
                      <Typography.Text className="platform">{content.author_username || "Source account unavailable"}</Typography.Text>
                      <Typography.Paragraph ellipsis={{ rows: 2 }}>{content.caption || "No caption available."}</Typography.Paragraph>
                      <Typography.Text type="secondary">
                        {formatDateTime(content.published_at)} · {content.location || content.primary_topic || "-"}
                      </Typography.Text>
                    </div>
                    <Button
                      type="text"
                      icon={<ArrowRightOutlined />}
                      onClick={(event) => {
                        event.stopPropagation();
                        onOpenContent(content);
                      }}
                    />
                  </List.Item>
                )}
              />
              {contentsExpanded && regionContents && regionContents.total_items > regionContents.page_size ? (
                <Flex className="si-comment-pagination" justify="flex-end">
                  <Pagination
                    current={regionContents.page}
                    pageSize={regionContents.page_size}
                    showSizeChanger={false}
                    size="small"
                    total={regionContents.total_items}
                    onChange={setContentsPage}
                  />
                </Flex>
              ) : null}
            </Card>
          ) : null}
        </Space>
      ) : null}
    </PortalDrawer>
  );
}

function RegionContentThumbnail({ content }: { content: GeoContentsResponse["items"][number] }) {
  if (!content.media_url) {
    return <div className="si-thumb" />;
  }

  const mediaUrl = contentMediaDisplayUrl(content.id, content.platform);

  return (
    <div className="si-thumb media">
      {isVideoMedia(content.media_type, content.content_type, content.media_url) ? (
        <video muted playsInline preload="metadata" src={mediaUrl} />
      ) : (
        <img alt={content.caption || "Content media"} loading="lazy" src={mediaUrl} />
      )}
    </div>
  );
}

function GeoBoundaryMap({
  compact = false,
  onRegionSelect,
  regions,
}: {
  compact?: boolean;
  onRegionSelect: (region: GeoRegionItem) => void;
  regions: GeoRegionItem[];
}) {
  const mapName = useMemo(
    () => `portal-geo-${regions.map((region) => `${region.region_code}-${region.content_count}`).join("-").slice(0, 80) || "empty"}`,
    [regions],
  );
  const featureCollection = useMemo(() => buildFeatureCollection(regions), [regions]);
  const hasBoundaries = featureCollection.features.length > 0;

  const option = useMemo(() => {
    if (hasBoundaries) {
      echarts.registerMap(mapName, featureCollection as Parameters<typeof echarts.registerMap>[1]);
      return {
        tooltip: {
          trigger: "item",
          formatter: (params: { data?: { content_count?: number; issue_count?: number }; name?: string }) =>
            `${params.name || "Region"}<br/>${formatCompact(params.data?.content_count ?? 0)} contents<br/>${formatNumber(params.data?.issue_count ?? 0)} issues`,
        },
        visualMap: {
          bottom: 8,
          left: 8,
          max: Math.max(1, ...regions.map((region) => region.content_count)),
          min: 0,
          text: ["High", "Low"],
          inRange: { color: ["#eef3ff", "#8da4ff", "#3157d5"] },
          textStyle: { color: "#6d768c" },
        },
        series: [
          {
            type: "map",
            map: mapName,
            roam: true,
            emphasis: { label: { show: true, color: "#141927" } },
            itemStyle: { borderColor: "#ffffff", borderWidth: 1 },
            data: regions.map((region) => ({
              name: region.region_name,
              value: region.content_count,
              content_count: region.content_count,
              issue_count: region.issue_count,
              region_code: region.region_code,
            })),
          },
        ],
      };
    }

    return {
      grid: { top: 12, right: 18, bottom: 24, left: 36 },
      tooltip: {
        trigger: "item",
        formatter: (params: { data?: [number, number, number, string, string, number] }) => {
          const data = params.data;
          return data ? `${data[3]}<br/>${formatCompact(data[2])} contents<br/>${formatNumber(data[5])} issues` : "";
        },
      },
      xAxis: { min: 94, max: 142, axisLabel: { color: "#8a93a8" }, splitLine: { lineStyle: { color: "#edf1f8" } } },
      yAxis: { min: -12, max: 8, axisLabel: { color: "#8a93a8" }, splitLine: { lineStyle: { color: "#edf1f8" } } },
      series: [
        {
          type: "scatter",
          data: regions.flatMap((region) =>
            region.longitude === null || region.latitude === null
              ? []
              : [
                  [
                    region.longitude,
                    region.latitude,
                    region.content_count,
                    region.region_name,
                    region.region_code,
                    region.issue_count,
                  ],
                ],
          ),
          symbolSize: (value: [number, number, number]) => Math.max(10, Math.min(38, Math.sqrt(value[2] || 1) * 4)),
          itemStyle: { color: "#3157d5", opacity: 0.72 },
        },
      ],
    };
  }, [featureCollection, hasBoundaries, mapName, regions]);

  const onEvents = useMemo(
    () => ({
      click: (params: { data?: { region_code?: string } | [number, number, number, string, string, number]; name?: string }) => {
        const regionCode = Array.isArray(params.data) ? params.data[4] : params.data?.region_code;
        const region = regions.find((item) => item.region_code === regionCode || item.region_name === params.name);
        if (region) {
          onRegionSelect(region);
        }
      },
    }),
    [onRegionSelect, regions],
  );

  if (!regions.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No geographic data available." />;
  }

  return <ReactECharts className={compact ? "si-geo-map compact" : "si-geo-map"} option={option} onEvents={onEvents} />;
}

function buildFeatureCollection(regions: GeoRegionItem[]) {
  const features = regions.flatMap((region) => {
    if (!region.boundary_geojson) {
      return [];
    }
    try {
      const parsed = JSON.parse(region.boundary_geojson) as { type?: string; properties?: Record<string, unknown>; geometry?: unknown };
      if (parsed.type === "Feature") {
        return [{ ...parsed, properties: { ...(parsed.properties ?? {}), name: region.region_name, region_code: region.region_code } }];
      }
      return [
        {
          geometry: parsed,
          properties: { name: region.region_name, region_code: region.region_code },
          type: "Feature",
        },
      ];
    } catch {
      return [];
    }
  });

  return {
    type: "FeatureCollection",
    features,
  };
}

function PortalKpiCard({
  icon,
  label,
  note,
  onClick,
  value,
}: {
  icon: ReactNode;
  label: string;
  note: string;
  onClick?: () => void;
  value: string;
}) {
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!onClick || (event.key !== "Enter" && event.key !== " ")) {
      return;
    }
    event.preventDefault();
    onClick();
  };
  return (
    <Card
      className={onClick ? "si-kpi-card clickable" : "si-kpi-card"}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      onKeyDown={handleKeyDown}
    >
      <Flex gap={12} align="center">
        <span className="si-kpi-icon">{icon}</span>
        <div>
          <Typography.Text type="secondary">{label}</Typography.Text>
          <strong>{value}</strong>
        </div>
      </Flex>
      <Typography.Text className="si-kpi-note">{note}</Typography.Text>
    </Card>
  );
}

function MetricBlock({ label, value }: { label: string; value: string }) {
  return (
    <div className="si-metric-block">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function LifecycleBadge({ status }: { status: string }) {
  return <span className={`si-status-badge ${lifecycleTone(status)}`}>{lifecycleLabel(status)}</span>;
}

function WarningBadge({ signal }: { signal: string }) {
  return (
    <span className="si-warning-badge">
      <ThunderboltOutlined /> {signal}
    </span>
  );
}

function FreshnessIndicator({
  compact = false,
  label,
  value,
}: {
  compact?: boolean;
  label: string;
  value: string | null | undefined;
}) {
  return (
    <Tooltip title={formatDateTime(value)}>
      <span className={compact ? "si-freshness compact" : "si-freshness"}>
        <ClockCircleOutlined /> {label}: {timeAgo(value)}
      </span>
    </Tooltip>
  );
}

function ScopeNote() {
  return (
    <div className="si-scope-note">
      <InfoCircleOutlined />
      <span>Locations mentioned or associated with monitored content, not user residence.</span>
    </div>
  );
}

function deltaText(kpi: { delta_percent?: number | null; delta_points?: number | null }) {
  const delta = kpi.delta_percent ?? kpi.delta_points ?? 0;
  const positive = delta >= 0;
  return `${positive ? "+" : ""}${formatNumber(delta)}${kpi.delta_points == null ? "%" : " pp"} vs previous period`;
}
