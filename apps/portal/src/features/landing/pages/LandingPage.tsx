import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  Empty,
  Flex,
  Layout,
  List,
  Progress,
  Row,
  Skeleton,
  Space,
  Statistic,
  Steps,
  Tag,
  Typography,
} from "antd";
import type { ReactNode } from "react";
import {
  BarChartOutlined,
  BookOutlined,
  CheckCircleOutlined,
  CommentOutlined,
  GlobalOutlined,
  GoogleOutlined,
  NumberOutlined,
  ReloadOutlined,
  SafetyOutlined,
  ShareAltOutlined,
} from "@ant-design/icons";
import ReactECharts from "echarts-for-react";

import { getPublicLandingSummary } from "@/lib/api/public";
import type { AnalyticsKpi, AnalyticsPoint, BreakdownItem, EnrichmentCoverage, PublicLandingSummary } from "@/lib/api/types";

type LandingPageProps = {
  isAuthenticated: boolean;
  navigate: (path: string, options?: { replace?: boolean }) => void;
};

const emptyCoverage: EnrichmentCoverage = {
  relevant: 0,
  skipped: 0,
  pending: 0,
  total: 0,
  coverage_rate: 0,
};

const emptySummary: PublicLandingSummary = {
  filters: {
    date_from: "",
    date_to: "",
  },
  kpis: [],
  content_volume: [],
  topic_distribution: [],
  top_entities: [],
  enrichment_coverage: emptyCoverage,
  source_count: 0,
  topic_count: 0,
};

const workflowSteps = [
  {
    description: "Memantau berbagai sumber media sosial secara real-time.",
    icon: <ShareAltOutlined />,
    title: "1. Crawling",
  },
  {
    description: "Mengklasifikasikan topik, entity, lokasi, dan relevansi.",
    icon: <SafetyOutlined />,
    title: "2. AI Enrichment",
  },
  {
    description: "Insight disajikan dalam visualisasi yang mudah dipahami.",
    icon: <BarChartOutlined />,
    title: "3. Analytics",
  },
];

export default function LandingPage({ isAuthenticated, navigate }: LandingPageProps) {
  const loginTarget = isAuthenticated ? "/analytics" : "/login";
  const [summary, setSummary] = useState<PublicLandingSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getPublicLandingSummary()
      .then((response) => {
        if (!cancelled) {
          setSummary(response);
        }
      })
      .catch((landingError) => {
        if (!cancelled) {
          setError(landingError instanceof Error ? landingError.message : "Ringkasan publik gagal dimuat.");
          setSummary(null);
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
  }, []);

  const data = summary ?? emptySummary;
  const totalContentKpi = findKpi(data.kpis, "total_content");
  const stats = useMemo(() => buildPublicStats(data), [data]);

  return (
    <Layout className="public-page">
      <Layout.Header className="public-topbar">
        <Flex className="public-topbar-inner" align="center" gap={24} wrap>
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">m</span>
            <span>Social Intelligence</span>
          </button>
          <nav className="public-nav">
            <a className="active" href="#home">
              Home
            </a>
            <a href="#features">Features</a>
            <a href="#about">About</a>
          </nav>
          <Button className="public-login-button" type="primary" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
            {isAuthenticated ? "Buka Analytics" : "Masuk dengan Google"}
          </Button>
        </Flex>
      </Layout.Header>

  <Layout.Content>
        <section className="hero-section" id="home">
          <Row className="hero-row" gutter={[48, 28]} align="middle">
            <Col xs={24} xl={12}>
              <div className="hero-copy">
                <Tag className="hero-pill" icon={<SafetyOutlined />} color="blue">
                  AI-Powered Social Media Intelligence
                </Tag>
                <Typography.Title>
                  Memahami Percakapan. Mengambil Keputusan. <strong>Dengan Kecerdasan AI.</strong>
                </Typography.Title>
                <Typography.Paragraph>
                  Social Intelligence memantau dan menganalisis percakapan di media sosial secara real-time,
                  lalu memperkaya data dengan AI untuk memberikan insight yang akurat, cepat, dan relevan bagi
                  organisasi Anda.
                </Typography.Paragraph>
                <Space size={14} wrap>
                  <Button type="primary" size="large" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
                    {isAuthenticated ? "Buka Analytics" : "Masuk dengan Google"}
                  </Button>
                  <Button size="large" icon={<BookOutlined />} href="#features">
                    Pelajari Lebih Lanjut
                  </Button>
                </Space>
                <Typography.Text className="security-note">
                  <CheckCircleOutlined /> Aman, privasi terjaga, dan data Anda terlindungi.
                </Typography.Text>
              </div>
            </Col>

            <Col xs={24} xl={12}>
              <Card className="hero-preview" title="Ringkasan Percakapan" extra={<Tag color="blue">7 Hari Terakhir</Tag>}>
                <Skeleton loading={loading && !summary} active paragraph={{ rows: 8 }}>
                  {error ? <Alert className="landing-alert" type="warning" showIcon message={error} /> : null}
                  <Row className="mention-row" gutter={[18, 12]} align="middle">
                    <Col xs={24} sm={8}>
                      <Statistic
                        title="Total Mentions"
                        value={formatNumber(totalContentKpi.value)}
                        suffix={<DeltaTag kpi={totalContentKpi} />}
                      />
                      <Typography.Text type="secondary">vs 7 hari sebelumnya</Typography.Text>
                    </Col>
                    <Col xs={24} sm={16}>
                      <ReactECharts className="mini-chart" option={lineOption(data.content_volume)} />
                    </Col>
                  </Row>
                  <Row className="preview-grid" gutter={[12, 12]}>
                    <Col xs={24} md={10}>
                      <div className="preview-subpanel">
                        <Typography.Text strong>Cakupan AI</Typography.Text>
                        <ReactECharts className="donut-chart" option={coverageOption(data.enrichment_coverage)} />
                      </div>
                    </Col>
                    <Col xs={24} md={14}>
                      <div className="preview-subpanel">
                        <Typography.Text strong>Topik Populer</Typography.Text>
                        <TopicBars items={data.topic_distribution} />
                      </div>
                    </Col>
                  </Row>
                </Skeleton>
              </Card>
            </Col>
          </Row>
        </section>

        <section className="stat-strip" id="features">
          <Skeleton loading={loading && !summary} active paragraph={{ rows: 2 }}>
            <Row gutter={[16, 16]}>
              {stats.map((stat) => (
                <Col key={stat.title} xs={24} sm={12} lg={6}>
                  <StatCard {...stat} />
                </Col>
              ))}
            </Row>
          </Skeleton>
        </section>

        <section className="insight-panel" id="about">
          <Typography.Title level={2}>Sekilas Insight</Typography.Title>
          <Skeleton loading={loading && !summary} active paragraph={{ rows: 8 }}>
            <Row gutter={[16, 16]}>
              <Col xs={24} lg={8}>
                <Card title="Tren Percakapan">
                  <ReactECharts className="panel-chart" option={lineOption(data.content_volume)} />
                </Card>
              </Col>
              <Col xs={24} lg={8}>
                <Card title="Distribusi Topik">
                  <TopicBars items={data.topic_distribution} />
                </Card>
              </Col>
              <Col xs={24} lg={8}>
                <Card title="Top Entities" extra={<a onClick={() => navigate(loginTarget)}>Lihat semua</a>}>
                  <EntityList items={data.top_entities} />
                </Card>
              </Col>
            </Row>
          </Skeleton>
        </section>

        <section className="workflow-section">
          <Typography.Title level={2}>Cara Kerja Social Intelligence</Typography.Title>
          <Steps className="workflow-steps" current={3} responsive items={workflowSteps} />
        </section>
      </Layout.Content>

      <Layout.Footer className="public-footer">
        <div>
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">m</span>
            <span>Social Intelligence</span>
          </button>
          <Typography.Paragraph>Platform analisis percakapan sosial dengan kecerdasan AI.</Typography.Paragraph>
        </div>
        <div>
          <Typography.Text strong>Privasi & Keamanan</Typography.Text>
          <Typography.Paragraph>Kami menjaga keamanan data dan privasi pengguna sesuai standar terbaik.</Typography.Paragraph>
        </div>
      </Layout.Footer>
    </Layout>
  );
}

function buildPublicStats(summary: PublicLandingSummary) {
  const totalContent = findKpi(summary.kpis, "total_content");
  return [
    {
      icon: <CommentOutlined />,
      note: deltaText(totalContent),
      title: "Konten Dianalisis",
      tone: "primary",
      value: formatCompact(totalContent.value),
    },
    {
      icon: <GlobalOutlined />,
      note: "Akun/source unik dalam periode ini",
      title: "Sumber Dipantau",
      tone: "success",
      value: formatCompact(summary.source_count),
    },
    {
      icon: <NumberOutlined />,
      note: "Kategori topik yang terdeteksi",
      title: "Kategori Topik",
      tone: "warning",
      value: formatCompact(summary.topic_count),
    },
    {
      icon: <ReloadOutlined />,
      note: "Konten yang sudah diproses AI",
      title: "Cakupan AI",
      tone: "info",
      value: `${formatNumber(summary.enrichment_coverage.coverage_rate)}%`,
    },
  ];
}

function StatCard({
  icon,
  note,
  title,
  tone,
  value,
}: {
  icon: ReactNode;
  note: string;
  title: string;
  tone: string;
  value: string;
}) {
  return (
    <Card className={`stat-card ${tone}`}>
      <Flex align="center" gap={16}>
        <span>{icon}</span>
        <Statistic title={title} value={value} />
      </Flex>
      <Typography.Paragraph>{note}</Typography.Paragraph>
    </Card>
  );
}

function TopicBars({ items }: { items: BreakdownItem[] }) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada data topik." />;
  }
  const maxValue = Math.max(...items.map((topic) => topic.value), 1);
  return (
    <List
      className="public-topic-list"
      dataSource={items}
      renderItem={(topic, index) => (
        <List.Item>
          <Flex className="public-progress-row" gap={12} align="center">
            <Typography.Text ellipsis className="public-progress-label">
              {formatLabel(topic.label)}
            </Typography.Text>
            <Progress
              percent={(topic.value / maxValue) * 100}
              showInfo={false}
              size="small"
              strokeColor={["#2563eb", "#3b82f6", "#6366f1", "#7c3aed", "#a855f7"][index % 5]}
            />
            <Typography.Text className="public-progress-value">{formatNumber(topic.percent)}%</Typography.Text>
          </Flex>
        </List.Item>
      )}
    />
  );
}

function EntityList({ items }: { items: BreakdownItem[] }) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Belum ada data entity." />;
  }
  return (
    <List
      className="entity-list"
      dataSource={items}
      renderItem={(entity, index) => (
        <List.Item>
          <List.Item.Meta
            avatar={<Avatar size={26}>{index + 1}</Avatar>}
            title={formatLabel(entity.label)}
            description={`${formatNumber(entity.value)} mentions`}
          />
          <Typography.Text className="entity-delta">{formatNumber(entity.percent)}%</Typography.Text>
        </List.Item>
      )}
    />
  );
}

function DeltaTag({ kpi }: { kpi: AnalyticsKpi }) {
  const delta = kpi.delta_percent ?? kpi.delta_points ?? 0;
  const positive = delta >= 0;
  return (
    <Tag color={positive ? "success" : "error"}>
      {positive ? "+" : ""}
      {formatNumber(delta)}
      {kpi.delta_points == null ? "%" : " pp"}
    </Tag>
  );
}

function lineOption(points: AnalyticsPoint[]) {
  return {
    grid: { top: 16, right: 10, bottom: 22, left: 34 },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: points.map((point) => formatShortDate(point.date)),
      axisLine: { lineStyle: { color: "#dfe7f6" } },
      axisLabel: { color: "#66708b", fontSize: 10 },
    },
    yAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "#eef2fb" } },
      axisLabel: { color: "#66708b", fontSize: 10 },
    },
    series: [
      {
        type: "line",
        smooth: true,
        data: points.map((point) => point.contents),
        symbolSize: 6,
        lineStyle: { width: 3, color: "#2563eb" },
        itemStyle: { color: "#2563eb" },
        areaStyle: { color: "rgba(37, 99, 235, 0.08)" },
      },
    ],
  };
}

function coverageOption(coverage: EnrichmentCoverage) {
  return {
    tooltip: { trigger: "item" },
    legend: { right: 0, top: "middle", orient: "vertical", textStyle: { color: "#66708b" } },
    series: [
      {
        type: "pie",
        radius: ["48%", "72%"],
        center: ["35%", "50%"],
        label: { show: false },
        data: [
          { name: "Relevant", value: coverage.relevant, itemStyle: { color: "#16b86a" } },
          { name: "Skipped", value: coverage.skipped, itemStyle: { color: "#cbd5e1" } },
          { name: "Pending", value: coverage.pending, itemStyle: { color: "#f59e0b" } },
        ],
      },
    ],
  };
}

function findKpi(kpis: AnalyticsKpi[], key: string): AnalyticsKpi {
  return kpis.find((kpi) => kpi.key === key) ?? { key, label: key, value: 0, previous_value: 0, delta_percent: 0 };
}

function deltaText(kpi: AnalyticsKpi) {
  const delta = kpi.delta_percent ?? kpi.delta_points ?? 0;
  const positive = delta >= 0;
  return `${positive ? "+" : ""}${formatNumber(delta)}${kpi.delta_points == null ? "%" : " pp"} vs 7 hari sebelumnya`;
}

function formatLabel(value: string) {
  const cleaned = (value || "Tidak diketahui").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  if (!cleaned) {
    return "Tidak diketahui";
  }
  if (cleaned.toLowerCase() === "tidak diketahui") {
    return "Tidak diketahui";
  }
  return cleaned
    .toLowerCase()
    .split(" ")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function formatNumber(value: number | string) {
  return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(Number(value) || 0);
}

function formatCompact(value: number | string) {
  return new Intl.NumberFormat("id-ID", {
    maximumFractionDigits: 1,
    notation: "compact",
    compactDisplay: "short",
  }).format(Number(value) || 0);
}

function formatShortDate(value: string) {
  if (!value) {
    return "";
  }
  return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short" }).format(new Date(value));
}
