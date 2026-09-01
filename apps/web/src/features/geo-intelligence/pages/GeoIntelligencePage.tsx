import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AimOutlined,
  CalendarOutlined,
  FileTextOutlined,
  GlobalOutlined,
  HeartOutlined,
  LinkOutlined,
  MessageOutlined,
  ReloadOutlined,
  SearchOutlined,
  ShareAltOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  Drawer,
  Empty,
  Flex,
  Form,
  Grid,
  Input,
  InputNumber,
  List,
  Pagination,
  Row,
  Segmented,
  Select,
  Skeleton,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  getGeoIntelligenceContents,
  getGeoIntelligencePoints,
  getGeoIntelligenceRegions,
  getGeoIntelligenceSummary,
  type GeoContentItem,
  type GeoIntelligenceQuery,
  type GeoIntelligenceSummary,
  type GeoPointItem,
  type GeoRegionItem,
  type GeoRegionLevel,
  type PlatformName,
  type SocialPlatform,
} from "../../../lib/api";
import { buildApiUrl } from "../../../lib/api/client";
import { formatDate, formatDateOnly, platformLabel } from "../../../lib/app-helpers";
import GeoIntelligenceMap, {
  type GeoMapViewport,
} from "../components/GeoIntelligenceMap";

const { Paragraph, Text, Title } = Typography;
const { useBreakpoint } = Grid;

export type GeoIntelligencePageProps = {
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
};

type FilterFormValues = {
  start_date?: string;
  end_date?: string;
  platform?: PlatformName;
  primary_topic?: string;
  subtopic?: string;
  issue_id?: number;
};

type QuickDateFilter = "today" | "7d" | "30d" | "custom";

type SelectedRegion = {
  level: GeoRegionLevel;
  region: GeoRegionItem;
};

function formatDateInput(value: Date) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function quickDateRange(value: Exclude<QuickDateFilter, "custom">) {
  const end = new Date();
  end.setHours(0, 0, 0, 0);
  const start = new Date(end);
  if (value === "7d") {
    start.setDate(end.getDate() - 6);
  } else if (value === "30d") {
    start.setDate(end.getDate() - 29);
  }
  return {
    start_date: formatDateInput(start),
    end_date: formatDateInput(end),
  };
}

function defaultFilterValues(activePlatform: PlatformName): FilterFormValues {
  return {
    ...quickDateRange("7d"),
    platform: activePlatform,
  };
}

function compactQuery(values: FilterFormValues): GeoIntelligenceQuery {
  return {
    start_date: values.start_date || null,
    end_date: values.end_date || null,
    platform: values.platform || null,
    primary_topic: values.primary_topic?.trim() || null,
    subtopic: values.subtopic?.trim() || null,
    issue_id: values.issue_id || null,
  };
}

function formatNumber(value: number | null | undefined) {
  return (value ?? 0).toLocaleString("id-ID");
}

function formatNullableNumber(value: number | null | undefined) {
  return value === null || value === undefined ? "-" : value.toLocaleString("id-ID");
}

function regionLevelLabel(level: GeoRegionLevel) {
  if (level === "province") {
    return "Province";
  }
  if (level === "regency") {
    return "Regency/City";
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

function compactCaption(value: string | null | undefined) {
  const text = value?.trim();
  if (!text) {
    return "No caption";
  }
  return text.length > 150 ? `${text.slice(0, 147)}...` : text;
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

function geoQualityRate(value: number | null | undefined, total: number | null | undefined) {
  if (!total) {
    return 0;
  }
  return Math.round(((value ?? 0) / total) * 1000) / 10;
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

export default function GeoIntelligencePage({
  activePlatform,
  platforms,
}: GeoIntelligencePageProps) {
  const [form] = Form.useForm<FilterFormValues>();
  const screens = useBreakpoint();
  const [quickDateFilter, setQuickDateFilter] = useState<QuickDateFilter>("7d");
  const [filters, setFilters] = useState<GeoIntelligenceQuery>(() =>
    compactQuery(defaultFilterValues(activePlatform)),
  );
  const [regionLevel, setRegionLevel] = useState<GeoRegionLevel>("province");
  const [focusRegion, setFocusRegion] = useState<GeoRegionItem | null>(null);
  const [focusSearch, setFocusSearch] = useState("");
  const [focusOptions, setFocusOptions] = useState<GeoRegionItem[]>([]);
  const [isFocusLoading, setIsFocusLoading] = useState(false);
  const [summary, setSummary] = useState<GeoIntelligenceSummary | null>(null);
  const [regions, setRegions] = useState<GeoRegionItem[]>([]);
  const [points, setPoints] = useState<GeoPointItem[]>([]);
  const [mapViewport, setMapViewport] = useState<GeoMapViewport | null>(null);
  const [selectedRegion, setSelectedRegion] = useState<SelectedRegion | null>(null);
  const [isRegionDrawerOpen, setIsRegionDrawerOpen] = useState(false);
  const [regionContents, setRegionContents] = useState<GeoContentItem[]>([]);
  const [regionContentTotal, setRegionContentTotal] = useState(0);
  const [regionContentPage, setRegionContentPage] = useState(1);
  const [regionContentPageSize, setRegionContentPageSize] = useState(20);
  const [isRegionContentLoading, setIsRegionContentLoading] = useState(false);
  const [regionContentError, setRegionContentError] = useState<string | null>(null);
  const [hasRegionContentLoaded, setHasRegionContentLoaded] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [isPointsLoading, setIsPointsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pointsError, setPointsError] = useState<string | null>(null);
  const focusLevel = geoFocusLevel(regionLevel);
  const focusSelectOptions = useMemo(() => {
    const byCode = new Map<string, GeoRegionItem>();
    if (focusRegion) {
      byCode.set(focusRegion.region_code, focusRegion);
    }
    focusOptions.forEach((region) => byCode.set(region.region_code, region));
    return Array.from(byCode.values());
  }, [focusOptions, focusRegion]);

  const loadGeoIntelligence = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [summaryResponse, regionResponse] = await Promise.all([
        getGeoIntelligenceSummary(filters),
        getGeoIntelligenceRegions({
          ...filters,
          level: regionLevel,
          limit: 50,
          parent_code: focusRegion?.region_code ?? null,
        }),
      ]);
      setSummary(summaryResponse);
      setRegions(regionResponse.items);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil data geo intelligence.");
    } finally {
      setIsLoading(false);
    }
  }, [filters, focusRegion?.region_code, regionLevel]);

  useEffect(() => {
    form.setFieldsValue({ platform: activePlatform });
    setFilters((current) => {
      if (current.platform === activePlatform) {
        return current;
      }
      return { ...current, platform: activePlatform };
    });
    setFocusRegion(null);
    setRegionContentPage(1);
  }, [activePlatform, form]);

  useEffect(() => {
    void loadGeoIntelligence();
  }, [loadGeoIntelligence, refreshTick]);

  useEffect(() => {
    if (!mapViewport) {
      setPoints([]);
      setPointsError(null);
      setIsPointsLoading(false);
      return;
    }

    let isCancelled = false;
    setIsPointsLoading(true);
    setPointsError(null);

    void getGeoIntelligencePoints({
      ...filters,
      limit: 500,
      north: mapViewport.north,
      south: mapViewport.south,
      east: mapViewport.east,
      west: mapViewport.west,
    })
      .then((pointResponse) => {
        if (!isCancelled) {
          setPoints(pointResponse.items);
        }
      })
      .catch((exc) => {
        if (!isCancelled) {
          setPoints([]);
          setPointsError(exc instanceof Error ? exc.message : "Gagal mengambil titik geo intelligence.");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsPointsLoading(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [filters, mapViewport, refreshTick]);

  useEffect(() => {
    setFocusSearch("");
    setFocusOptions([]);
    setIsFocusLoading(false);
  }, [focusLevel]);

  useEffect(() => {
    setPoints([]);
    setPointsError(null);
  }, [focusRegion?.region_code]);

  useEffect(() => {
    const normalizedSearch = focusSearch.trim();
    if (!focusLevel || normalizedSearch.length < 2) {
      setFocusOptions([]);
      setIsFocusLoading(false);
      return;
    }

    let isCancelled = false;
    setIsFocusLoading(true);
    const timer = window.setTimeout(() => {
      getGeoIntelligenceRegions({
        ...filters,
        level: focusLevel,
        limit: 20,
        search: normalizedSearch,
      })
        .then((response) => {
          if (!isCancelled) {
            setFocusOptions(response.items);
          }
        })
        .catch(() => {
          if (!isCancelled) {
            setFocusOptions([]);
          }
        })
        .finally(() => {
          if (!isCancelled) {
            setIsFocusLoading(false);
          }
        });
    }, 250);

    return () => {
      isCancelled = true;
      window.clearTimeout(timer);
    };
  }, [filters, focusLevel, focusSearch]);

  useEffect(() => {
    if (!isRegionDrawerOpen || !selectedRegion) {
      return;
    }

    let isCancelled = false;
    setIsRegionContentLoading(true);
    setRegionContentError(null);
    setHasRegionContentLoaded(false);

    void getGeoIntelligenceContents({
      ...filters,
      level: selectedRegion.level,
      region_code: selectedRegion.region.region_code,
      page: regionContentPage,
      page_size: regionContentPageSize,
    })
      .then((contentResponse) => {
        if (!isCancelled) {
          setRegionContents(contentResponse.items);
          setRegionContentTotal(contentResponse.total);
          setHasRegionContentLoaded(true);
        }
      })
      .catch((exc) => {
        if (!isCancelled) {
          setRegionContents([]);
          setRegionContentTotal(0);
          setRegionContentError(exc instanceof Error ? exc.message : "Gagal mengambil konten wilayah.");
          setHasRegionContentLoaded(true);
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsRegionContentLoading(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [
    filters,
    isRegionDrawerOpen,
    refreshTick,
    regionContentPage,
    regionContentPageSize,
    selectedRegion,
  ]);

  function handleFilterSubmit(values: FilterFormValues) {
    setFilters(compactQuery(values));
    setFocusRegion(null);
    setRegionContentPage(1);
  }

  function handleResetFilters() {
    const nextValues = defaultFilterValues(activePlatform);
    form.resetFields();
    form.setFieldsValue(nextValues);
    setQuickDateFilter("7d");
    setFilters(compactQuery(nextValues));
    setFocusRegion(null);
    setRegionContentPage(1);
  }

  function handleQuickDateFilterChange(value: QuickDateFilter) {
    setQuickDateFilter(value);
    if (value === "custom") {
      return;
    }
    const nextValues = {
      ...form.getFieldsValue(),
      ...quickDateRange(value),
    };
    form.setFieldsValue(nextValues);
    setFilters(compactQuery(nextValues));
    setFocusRegion(null);
    setRegionContentPage(1);
  }

  function handleRegionLevelChange(value: GeoRegionLevel) {
    setRegionLevel(value);
    setFocusRegion(null);
    setSelectedRegion(null);
    setIsRegionDrawerOpen(false);
    setRegionContents([]);
    setRegionContentTotal(0);
    setRegionContentPage(1);
    setRegionContentError(null);
  }

  function handleSelectRegion(region: GeoRegionItem) {
    setSelectedRegion({ level: regionLevel, region });
    setIsRegionDrawerOpen(true);
    setRegionContentPage(1);
  }

  function handleFocusRegionChange(regionCode: string | undefined) {
    const selectedFocus = focusSelectOptions.find((region) => region.region_code === regionCode) ?? null;
    setFocusRegion(selectedFocus);
    setSelectedRegion(null);
    setIsRegionDrawerOpen(false);
    setRegionContents([]);
    setRegionContentTotal(0);
    setRegionContentPage(1);
    setRegionContentError(null);
  }

  function handleCloseRegionDrawer() {
    setIsRegionDrawerOpen(false);
    setSelectedRegion(null);
  }

  function openContentItem(item: GeoContentItem) {
    window.open(item.content_url, "_blank", "noreferrer");
  }

  const handleViewportChange = useCallback((viewport: GeoMapViewport) => {
    const nextViewport = normalizeViewport(viewport);
    setMapViewport((current) => (isSameViewport(current, nextViewport) ? current : nextViewport));
  }, []);

  function handleRefresh() {
    setRefreshTick((current) => current + 1);
  }

  const topRegion = summary?.top_regency || summary?.top_province;
  const matchRate = useMemo(
    () => geoQualityRate(summary?.matched, summary?.total_geocoded_content),
    [summary],
  );
  const partialMatchRate = useMemo(
    () => geoQualityRate(summary?.partial_match, summary?.total_geocoded_content),
    [summary],
  );
  const ambiguousRate = useMemo(
    () => geoQualityRate(summary?.ambiguous, summary?.total_geocoded_content),
    [summary],
  );
  const selectedRegionCode = selectedRegion?.level === regionLevel ? selectedRegion.region.region_code : null;
  const drawerContentCount = hasRegionContentLoaded
    ? regionContentTotal
    : selectedRegion?.region.content_count ?? 0;
  const drawerIssueCount = selectedRegion?.region.issue_count ?? 0;
  const drawerWidth = screens.md ? 500 : "100vw";

  const columns: ColumnsType<GeoRegionItem> = [
    {
      title: "Region",
      dataIndex: "region_name",
      key: "region_name",
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value}</Text>
          <Text type="secondary">{row.region_code}</Text>
        </Space>
      ),
    },
    {
      title: "Content",
      dataIndex: "content_count",
      key: "content_count",
      width: 120,
      align: "right",
      render: (value: number, row) => (
        <Button type="link" onClick={() => handleSelectRegion(row)}>
          {formatNumber(value)}
        </Button>
      ),
      sorter: (a, b) => a.content_count - b.content_count,
      defaultSortOrder: "descend",
    },
    {
      title: "Issue",
      dataIndex: "issue_count",
      key: "issue_count",
      width: 100,
      align: "right",
      render: (value: number) => formatNumber(value),
      sorter: (a, b) => a.issue_count - b.issue_count,
    },
  ];

  return (
    <div className="page-section geo-intelligence-page">
      <Flex justify="space-between" align="start" gap={16} wrap="wrap">
        <div>
          <Text className="eyebrow-text">Geo Analytics</Text>
          <Title level={2} style={{ marginBottom: 4 }}>
            Geo Intelligence
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {platformLabel(filters.platform || activePlatform, platforms)} geocoded social content
          </Paragraph>
        </div>
        <Button icon={<ReloadOutlined />} loading={isLoading || isPointsLoading} onClick={handleRefresh}>
          Refresh
        </Button>
      </Flex>

      <Card className="panel-card" style={{ marginTop: 16 }}>
        <Form
          form={form}
          layout="vertical"
          initialValues={defaultFilterValues(activePlatform)}
          onValuesChange={(changedValues) => {
            if ("start_date" in changedValues || "end_date" in changedValues) {
              setQuickDateFilter("custom");
            }
          }}
          onFinish={handleFilterSubmit}
        >
          <Flex gap={12} wrap="wrap" align="end">
            <Form.Item label="Quick Date" style={{ marginBottom: 0 }}>
              <Segmented
                value={quickDateFilter}
                onChange={(value) => handleQuickDateFilterChange(value as QuickDateFilter)}
                options={[
                  { label: "Today", value: "today" },
                  { label: "7 Days", value: "7d" },
                  { label: "30 Days", value: "30d" },
                  { label: "Custom", value: "custom" },
                ]}
              />
            </Form.Item>
            <Form.Item label="Date Range" style={{ marginBottom: 0 }}>
              <Space.Compact>
                <Form.Item name="start_date" noStyle>
                  <Input type="date" aria-label="Start date" />
                </Form.Item>
                <Form.Item name="end_date" noStyle>
                  <Input type="date" aria-label="End date" />
                </Form.Item>
              </Space.Compact>
            </Form.Item>
            <Form.Item label="Platform" name="platform" style={{ minWidth: 180, marginBottom: 0 }}>
              <Select
                allowClear
                showSearch
                options={platforms.map((platform) => ({
                  label: platform.display_name,
                  value: platform.name,
                }))}
              />
            </Form.Item>
            <Form.Item label="Topic" name="primary_topic" style={{ minWidth: 220, marginBottom: 0 }}>
              <Input placeholder="Primary topic" allowClear />
            </Form.Item>
            <Form.Item label="Subtopic" name="subtopic" style={{ minWidth: 200, marginBottom: 0 }}>
              <Input placeholder="Subtopic" allowClear />
            </Form.Item>
            <Form.Item label="Issue" name="issue_id" style={{ minWidth: 140, marginBottom: 0 }}>
              <InputNumber min={1} placeholder="Issue ID" style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item style={{ marginBottom: 0 }}>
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

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic title="Geo Content" value={summary?.total_geocoded_content ?? 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic title="Regions" value={summary?.region_count ?? regions.length} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic title="Issues" value={summary?.issue_count ?? 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic
              title="Top Region"
              value={topRegion?.content_count ?? 0}
              prefix={<GlobalOutlined />}
              suffix={<Text type="secondary">Content</Text>}
            />
            <Text type="secondary">{topRegion?.region_name || "-"}</Text>
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24}>
          <Card className="panel-card" size="small" title="Geo Data Quality">
            <Space size={8} wrap>
              <Tag color="success">Matched {matchRate}%</Tag>
              <Tag color="warning">Partial {partialMatchRate}%</Tag>
              <Tag>Ambiguous Admin {ambiguousRate}%</Tag>
              <Text type="secondary">
                {formatNumber(summary?.matched)} matched | {formatNumber(summary?.partial_match)} partial |{" "}
                {formatNumber(summary?.ambiguous)} ambiguous
              </Text>
            </Space>
          </Card>
        </Col>
      </Row>

      <Flex justify="space-between" align="center" gap={12} wrap="wrap" style={{ marginTop: 16, marginBottom: 12 }}>
        <Segmented
          value={regionLevel}
          onChange={(value) => handleRegionLevelChange(value as GeoRegionLevel)}
          options={[
            { label: "Province", value: "province" },
            { label: "Regency/City", value: "regency" },
            { label: "District", value: "district" },
            { label: "Village", value: "village" },
          ]}
        />
        <Space size={8} wrap>
          {focusLevel ? (
            <Select
              allowClear
              className="geo-focus-select"
              filterOption={false}
              loading={isFocusLoading}
              notFoundContent={
                isFocusLoading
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
              placeholder={geoFocusPlaceholder(regionLevel)}
              showSearch
              size="small"
              value={focusRegion?.region_code}
              onChange={handleFocusRegionChange}
              onClear={() => handleFocusRegionChange(undefined)}
              onSearch={setFocusSearch}
            />
          ) : null}
          <Tag icon={<AimOutlined />}>{formatNumber(regions.length)} regions</Tag>
          <Tag>{isPointsLoading ? "loading location points" : `${formatNumber(points.length)} content location points`}</Tag>
        </Space>
      </Flex>

      <GeoIntelligenceMap
        focusRegion={focusRegion}
        focusRegionLevel={focusLevel}
        regions={regions}
        points={points}
        level={regionLevel}
        loading={isLoading}
        pointsLoading={isPointsLoading}
        pointsError={pointsError}
        selectedRegionCode={selectedRegionCode}
        onViewportChange={handleViewportChange}
        onRegionSelect={handleSelectRegion}
      />

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={15}>
          <Card className="panel-card" title="Top Regions">
            <Table
              rowKey="region_code"
              loading={isLoading}
              columns={columns}
              dataSource={regions}
              rowClassName="geo-region-table-row"
              onRow={(record) => ({
                onClick: () => handleSelectRegion(record),
              })}
              pagination={{ pageSize: 10, showSizeChanger: false }}
            />
          </Card>
        </Col>
        <Col xs={24} lg={9}>
          <Card className="panel-card" title="Regional Insights">
            <Space direction="vertical" size={16} style={{ width: "100%" }}>
              <Flex justify="space-between" align="center">
                <Text type="secondary">Top Province</Text>
                <Text strong>{summary?.top_province?.region_name || "-"}</Text>
              </Flex>
              <Flex justify="space-between" align="center">
                <Text type="secondary">Top Regency/City</Text>
                <Text strong>{summary?.top_regency?.region_name || "-"}</Text>
              </Flex>
              <Flex justify="space-between" align="center">
                <Text type="secondary">Distinct Issues in Top Region</Text>
                <Text strong>{formatNumber(topRegion?.issue_count)}</Text>
              </Flex>
              <Flex justify="space-between" align="center">
                <Text type="secondary">Detail Points Loaded</Text>
                <Text strong>{formatNumber(points.length)}</Text>
              </Flex>
            </Space>
          </Card>
        </Col>
      </Row>

      <Drawer
        open={isRegionDrawerOpen}
        title={
          <Flex vertical gap={2}>
            <Text className="eyebrow-text">{selectedRegion ? regionLevelLabel(selectedRegion.level) : "Region"}</Text>
            <Text strong>{selectedRegion?.region.region_name || "Region content"}</Text>
            <Text type="secondary">
              {formatNumber(drawerContentCount)} Content | {formatNumber(drawerIssueCount)} Issues
            </Text>
          </Flex>
        }
        placement="right"
        width={drawerWidth}
        onClose={handleCloseRegionDrawer}
      >
        {selectedRegion ? (
          <Flex vertical gap={16}>
            <Card className="panel-card" size="small">
              <Space direction="vertical" size={4}>
                <Text type="secondary">Selected filters</Text>
                <Space size={8} wrap>
                  <Tag>{formatDateOnly(filters.start_date)} - {formatDateOnly(filters.end_date)}</Tag>
                  {filters.platform ? <Tag>{platformLabel(filters.platform, platforms)}</Tag> : null}
                  {filters.primary_topic ? <Tag color="blue">{filters.primary_topic}</Tag> : null}
                  {filters.subtopic ? <Tag>{filters.subtopic}</Tag> : null}
                  {filters.issue_id ? <Tag color="purple">Issue #{filters.issue_id}</Tag> : null}
                </Space>
              </Space>
            </Card>

            {regionContentError ? (
              <Alert type="error" showIcon message={regionContentError} />
            ) : null}

            {isRegionContentLoading && regionContents.length === 0 ? (
              <div data-testid="region-content-loading">
                <Skeleton active paragraph={{ rows: 8 }} />
              </div>
            ) : null}

            {!isRegionContentLoading && !regionContentError && regionContents.length === 0 ? (
              <Empty description="No content found for this region in the selected period." />
            ) : null}

            {regionContents.length > 0 ? (
              <>
                <List
                  loading={isRegionContentLoading}
                  dataSource={regionContents}
                  renderItem={(item) => (
                    <List.Item
                      className="geo-content-list-item"
                      role="button"
                      tabIndex={0}
                      onClick={() => openContentItem(item)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          openContentItem(item);
                        }
                      }}
                    >
                      <List.Item.Meta
                        avatar={
                          <Avatar
                            shape="square"
                            size={72}
                            src={item.media_url ? contentMediaDisplayUrl(item.media_url) : undefined}
                            icon={<FileTextOutlined />}
                          />
                        }
                        title={
                          <Flex justify="space-between" align="start" gap={8}>
                            <Text strong>{compactCaption(item.caption)}</Text>
                            <Button
                              type="link"
                              size="small"
                              icon={<LinkOutlined />}
                              onClick={(event) => {
                                event.stopPropagation();
                                openContentItem(item);
                              }}
                            >
                              Open post
                            </Button>
                          </Flex>
                        }
                        description={
                          <Space direction="vertical" size={6} style={{ width: "100%" }}>
                            <Text type="secondary">
                              {item.author_username ? `@${item.author_username}` : "Unknown account"} |{" "}
                              {platformLabel(item.platform, platforms)}
                            </Text>
                            <Text type="secondary">
                              <CalendarOutlined /> {formatDate(item.published_at)}
                            </Text>
                            <Space size={4} wrap>
                              {item.primary_topic ? <Tag color="blue">Topic: {item.primary_topic}</Tag> : null}
                              {item.subtopic ? <Tag>Subtopic: {item.subtopic}</Tag> : null}
                              {item.issue_name ? <Tag color="purple">Issue: {item.issue_name}</Tag> : null}
                              <Tag>{item.geo_status}</Tag>
                            </Space>
                            <Space size={12} wrap>
                              <Text type="secondary">
                                <HeartOutlined /> {formatNullableNumber(item.like_count)}
                              </Text>
                              <Text type="secondary">
                                <MessageOutlined /> {formatNullableNumber(item.comment_count)}
                              </Text>
                              <Text type="secondary">
                                <ShareAltOutlined /> {formatNullableNumber(item.share_count)}
                              </Text>
                            </Space>
                          </Space>
                        }
                      />
                    </List.Item>
                  )}
                />

                <Flex justify="end">
                  <Pagination
                    current={regionContentPage}
                    pageSize={regionContentPageSize}
                    total={regionContentTotal}
                    showSizeChanger
                    onChange={(page, pageSize) => {
                      setRegionContentPage(page);
                      setRegionContentPageSize(pageSize);
                    }}
                  />
                </Flex>
              </>
            ) : null}
          </Flex>
        ) : null}
      </Drawer>
    </div>
  );
}
