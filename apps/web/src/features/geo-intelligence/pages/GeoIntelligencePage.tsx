import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AimOutlined,
  GlobalOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Flex,
  Form,
  Input,
  InputNumber,
  Row,
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  getGeoIntelligencePoints,
  getGeoIntelligenceRegions,
  getGeoIntelligenceSummary,
  type GeoIntelligenceQuery,
  type GeoIntelligenceSummary,
  type GeoPointItem,
  type GeoRegionItem,
  type GeoRegionLevel,
  type PlatformName,
  type SocialPlatform,
} from "../../../lib/api";
import { platformLabel } from "../../../lib/app-helpers";
import GeoIntelligenceMap, {
  DETAIL_ZOOM_THRESHOLD,
  type GeoMapViewport,
} from "../components/GeoIntelligenceMap";

const { Paragraph, Text, Title } = Typography;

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
  const [filters, setFilters] = useState<GeoIntelligenceQuery>({ platform: activePlatform });
  const [regionLevel, setRegionLevel] = useState<GeoRegionLevel>("province");
  const [summary, setSummary] = useState<GeoIntelligenceSummary | null>(null);
  const [regions, setRegions] = useState<GeoRegionItem[]>([]);
  const [points, setPoints] = useState<GeoPointItem[]>([]);
  const [mapViewport, setMapViewport] = useState<GeoMapViewport | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [isPointsLoading, setIsPointsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pointsError, setPointsError] = useState<string | null>(null);

  const loadGeoIntelligence = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [summaryResponse, regionResponse] = await Promise.all([
        getGeoIntelligenceSummary(filters),
        getGeoIntelligenceRegions({ ...filters, level: regionLevel, limit: 50 }),
      ]);
      setSummary(summaryResponse);
      setRegions(regionResponse.items);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Gagal mengambil data geo intelligence.");
    } finally {
      setIsLoading(false);
    }
  }, [filters, regionLevel]);

  useEffect(() => {
    form.setFieldsValue({ platform: activePlatform });
    setFilters((current) => {
      if (current.platform === activePlatform) {
        return current;
      }
      return { ...current, platform: activePlatform };
    });
  }, [activePlatform, form]);

  useEffect(() => {
    void loadGeoIntelligence();
  }, [loadGeoIntelligence, refreshTick]);

  useEffect(() => {
    if (!mapViewport || mapViewport.zoom < DETAIL_ZOOM_THRESHOLD) {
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

  function handleFilterSubmit(values: FilterFormValues) {
    setFilters(compactQuery(values));
  }

  function handleResetFilters() {
    const nextValues = { platform: activePlatform };
    form.resetFields();
    form.setFieldsValue(nextValues);
    setFilters(nextValues);
  }

  const handleViewportChange = useCallback((viewport: GeoMapViewport) => {
    const nextViewport = normalizeViewport(viewport);
    setMapViewport((current) => (isSameViewport(current, nextViewport) ? current : nextViewport));
  }, []);

  function handleRefresh() {
    setRefreshTick((current) => current + 1);
  }

  const topRegion = summary?.top_regency || summary?.top_province;
  const matchRate = useMemo(() => {
    if (!summary?.total_geocoded_content) {
      return 0;
    }
    return Math.round((summary.matched / summary.total_geocoded_content) * 1000) / 10;
  }, [summary]);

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
      render: (value: number) => formatNumber(value),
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
          initialValues={{ platform: activePlatform }}
          onFinish={handleFilterSubmit}
        >
          <Flex gap={12} wrap="wrap" align="end">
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
            <Statistic title="Total Geo Content" value={summary?.total_geocoded_content ?? 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic title="Matched" value={summary?.matched ?? 0} suffix={<Text type="secondary">{matchRate}%</Text>} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic title="Partial Match" value={summary?.partial_match ?? 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card className="panel-card">
            <Statistic title="Ambiguous Admin" value={summary?.ambiguous ?? 0} />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24}>
          <Card className="panel-card">
            <Statistic title="Top Region" value={topRegion?.content_count ?? 0} prefix={<GlobalOutlined />} />
            <Text type="secondary">{topRegion?.region_name || "-"}</Text>
          </Card>
        </Col>
      </Row>

      <Flex justify="space-between" align="center" gap={12} wrap="wrap" style={{ marginTop: 16, marginBottom: 12 }}>
        <Segmented
          value={regionLevel}
          onChange={(value) => setRegionLevel(value as GeoRegionLevel)}
          options={[
            { label: "Province", value: "province" },
            { label: "Regency/City", value: "regency" },
            { label: "District", value: "district" },
            { label: "Village", value: "village" },
          ]}
        />
        <Space size={8} wrap>
          <Tag icon={<AimOutlined />}>{formatNumber(regions.length)} regions</Tag>
          <Tag>{isPointsLoading ? "loading detail points" : `${formatNumber(points.length)} viewport points`}</Tag>
        </Space>
      </Flex>

      <GeoIntelligenceMap
        regions={regions}
        points={points}
        level={regionLevel}
        loading={isLoading}
        pointsLoading={isPointsLoading}
        pointsError={pointsError}
        onViewportChange={handleViewportChange}
      />

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={15}>
          <Card className="panel-card" title="Top Regions">
            <Table
              rowKey="region_code"
              loading={isLoading}
              columns={columns}
              dataSource={regions}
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
    </div>
  );
}
