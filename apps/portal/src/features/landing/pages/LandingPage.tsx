import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, Col, Empty, Flex, Layout, List, Progress, Row, Skeleton, Space, Tag, Typography } from "antd";
import type { ReactNode } from "react";
import {
  AlertOutlined,
  ArrowRightOutlined,
  CheckCircleOutlined,
  CommentOutlined,
  EnvironmentOutlined,
  FileSearchOutlined,
  GoogleOutlined,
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

const capabilities = [
  {
    copy: "Detect emerging issues early with real-time monitoring and trend analysis.",
    icon: <AlertOutlined />,
    title: "Issue Detection",
  },
  {
    copy: "See where conversations happen with location insights across Indonesia.",
    icon: <EnvironmentOutlined />,
    title: "Geographic Intelligence",
  },
  {
    copy: "Understand public response within each issue through sentiment, themes, and emotion context.",
    icon: <CommentOutlined />,
    title: "Conversation Intelligence",
  },
  {
    copy: "Access top content and source evidence behind every insight.",
    icon: <FileSearchOutlined />,
    title: "Content Evidence",
  },
];

const businessValue = [
  ["Detect Earlier", "Temukan issue sebelum berkembang menjadi krisis."],
  ["Reduce Manual Monitoring", "Kurangi waktu analis membaca ribuan content secara manual."],
  ["Understand Public Response", "Ketahui bagaimana audience merespons issue tertentu."],
  ["Act With Evidence", "Telusuri insight sampai ke content sumber."],
];

const useCases = [
  ["Government", "Public issue & policy monitoring"],
  ["Corporate / Brand", "Reputation & crisis intelligence"],
  ["PR & Communication", "Media and audience monitoring"],
  ["Media", "Emerging issue discovery"],
];

const processSteps = [
  ["Collect", "Monitor public content from configured social sources."],
  ["Understand", "Enrich content with topic, entity, event, and location context."],
  ["Detect", "Surface issues that are active, emerging, or cooling down."],
  ["Decide", "Trace insights back to content evidence before taking action."],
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
  const previewStats = useMemo(() => buildPreviewStats(data), [data]);

  return (
    <Layout className="public-page si-landing">
      <Layout.Header className="public-topbar">
        <Flex className="public-topbar-inner" align="center" gap={24} wrap>
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">m</span>
            <span>Social Intelligence</span>
          </button>
          <nav className="public-nav">
            <a href="#capabilities">Capabilities</a>
            <a href="#value">Business Value</a>
            <a href="#use-cases">Use Cases</a>
            <a href="#process">How It Works</a>
          </nav>
          <Button className="public-login-button" type="primary" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
            {isAuthenticated ? "Open Portal" : "Masuk dengan Google"}
          </Button>
        </Flex>
      </Layout.Header>

      <Layout.Content>
        <section className="hero-section si-hero" id="home">
          <Row className="hero-row" gutter={[52, 32]} align="middle">
            <Col xs={24} xl={12}>
              <div className="hero-copy">
                <span className="hero-pill">Social media intelligence for faster decisions</span>
                <Typography.Title>Understand what matters before it becomes bigger.</Typography.Title>
                <Typography.Paragraph>
                  Detect emerging issues earlier, understand where conversations are developing, and trace every insight back to the
                  evidence that supports it.
                </Typography.Paragraph>
                <Space size={12} wrap>
                  <Button type="primary" size="large" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
                    Masuk dengan Google
                  </Button>
                  <Button size="large" icon={<ArrowRightOutlined />} href="#capabilities">
                    See Platform
                  </Button>
                </Space>
                <Typography.Text className="security-note">
                  <CheckCircleOutlined /> Authorized Google accounts only.
                </Typography.Text>
              </div>
            </Col>
            <Col xs={24} xl={12}>
              <Card className="hero-preview si-product-preview" title="Social Intelligence Portal" extra={<Tag color="blue">Last 7 Days</Tag>}>
                <Skeleton loading={loading && !summary} active paragraph={{ rows: 8 }}>
                  {error ? <Alert className="landing-alert" type="warning" showIcon message={error} /> : null}
                  <Row gutter={[10, 10]}>
                    {previewStats.map((stat) => (
                      <Col key={stat.title} xs={24} sm={8}>
                        <div className="si-preview-kpi">
                          <span>{stat.title}</span>
                          <strong>{stat.value}</strong>
                          <small>{stat.note}</small>
                        </div>
                      </Col>
                    ))}
                  </Row>
                  <Row className="preview-grid" gutter={[12, 12]}>
                    <Col xs={24} md={14}>
                      <div className="preview-subpanel">
                        <Flex justify="space-between" align="center">
                          <Typography.Text strong>Conversation Activity</Typography.Text>
                          <Tag>Contents</Tag>
                        </Flex>
                        <ReactECharts className="mini-chart" option={lineOption(data.content_volume)} />
                      </div>
                    </Col>
                    <Col xs={24} md={10}>
                      <div className="preview-subpanel">
                        <Typography.Text strong>Geographic Hotspots</Typography.Text>
                        <div className="si-mini-map">
                          <span className="hotspot h1" />
                          <span className="hotspot h2" />
                          <span className="hotspot h3" />
                          <span className="si-map-label l1">Jakarta</span>
                          <span className="si-map-label l2">NTT</span>
                        </div>
                      </div>
                    </Col>
                    <Col span={24}>
                      <div className="preview-subpanel">
                        <Typography.Text strong>What's Trending Now</Typography.Text>
                        <TopicBars items={data.topic_distribution.slice(0, 3)} />
                      </div>
                    </Col>
                  </Row>
                </Skeleton>
              </Card>
            </Col>
          </Row>
        </section>

        <LandingSection id="capabilities" eyebrow="Capabilities" title="A portal built for early detection." subtitle="Issue, geography, conversation, and evidence stay connected in one workflow.">
          <Row gutter={[16, 16]}>
            {capabilities.map((item) => (
              <Col key={item.title} xs={24} md={12} xl={6}>
                <FeatureCard {...item} />
              </Col>
            ))}
          </Row>
        </LandingSection>

        <LandingSection id="value" eyebrow="Business Value" title="From monitoring to faster decisions" subtitle="The product value is speed, clarity, and evidence, not just charts.">
          <Row gutter={[16, 16]}>
            {businessValue.map(([title, copy]) => (
              <Col key={title} xs={24} md={12} xl={6}>
                <Card className="si-value-card">
                  <Typography.Title level={3}>{title}</Typography.Title>
                  <Typography.Paragraph>{copy}</Typography.Paragraph>
                </Card>
              </Col>
            ))}
          </Row>
        </LandingSection>

        <LandingSection id="use-cases" eyebrow="Use Cases" title="Built for teams that need to know early." subtitle="Use the same evidence-led workflow across public, corporate, and media contexts.">
          <Row gutter={[16, 16]}>
            {useCases.map(([title, copy]) => (
              <Col key={title} xs={24} md={12} xl={6}>
                <Card className="si-use-card">
                  <Typography.Title level={3}>{title}</Typography.Title>
                  <Typography.Paragraph>{copy}</Typography.Paragraph>
                </Card>
              </Col>
            ))}
          </Row>
        </LandingSection>

        <LandingSection id="process" eyebrow="How It Works" title="Collect. Understand. Detect. Decide." subtitle="A simple operating model for turning public conversation into action.">
          <Row gutter={[16, 16]}>
            {processSteps.map(([title, copy], index) => (
              <Col key={title} xs={24} md={12} xl={6}>
                <Card className="si-process-card">
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <Typography.Title level={3}>{title}</Typography.Title>
                  <Typography.Paragraph>{copy}</Typography.Paragraph>
                </Card>
              </Col>
            ))}
          </Row>
        </LandingSection>

        <section className="si-landing-cta">
          <div>
            <Typography.Title level={2}>Start with the issues that need attention now.</Typography.Title>
            <Typography.Paragraph>Access is protected by Google OAuth and authorized accounts.</Typography.Paragraph>
          </div>
          <Button type="primary" size="large" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
            Masuk dengan Google
          </Button>
        </section>
      </Layout.Content>

      <Layout.Footer className="public-footer">
        <div>
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">m</span>
            <span>Social Intelligence</span>
          </button>
          <Typography.Paragraph>Early detection, understanding, evidence, and decision support.</Typography.Paragraph>
        </div>
        <Typography.Paragraph>Public portal for authorized users.</Typography.Paragraph>
      </Layout.Footer>
    </Layout>
  );
}

function LandingSection({
  children,
  eyebrow,
  id,
  subtitle,
  title,
}: {
  children: ReactNode;
  eyebrow: string;
  id: string;
  subtitle: string;
  title: string;
}) {
  return (
    <section className="si-landing-section" id={id}>
      <div className="si-section-heading">
        <span className="eyebrow">{eyebrow}</span>
        <Typography.Title level={2}>{title}</Typography.Title>
        <Typography.Paragraph>{subtitle}</Typography.Paragraph>
      </div>
      {children}
    </section>
  );
}

function FeatureCard({ copy, icon, title }: { copy: string; icon: ReactNode; title: string }) {
  return (
    <Card className="stat-card si-feature-card">
      <span className="kpi-icon">{icon}</span>
      <Typography.Title level={3}>{title}</Typography.Title>
      <Typography.Paragraph>{copy}</Typography.Paragraph>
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
              strokeColor={["#3157d5", "#1f9d65", "#e25555"][index % 3]}
            />
            <Typography.Text className="public-progress-value">{formatNumber(topic.percent)}%</Typography.Text>
          </Flex>
        </List.Item>
      )}
    />
  );
}

function buildPreviewStats(summary: PublicLandingSummary) {
  const totalContent = findKpi(summary.kpis, "total_content");
  const totalEngagement = findKpi(summary.kpis, "total_engagement");
  return [
    {
      note: deltaText(totalContent),
      title: "Contents",
      value: formatCompact(totalContent.value),
    },
    {
      note: `${formatNumber(summary.topic_count)} topics`,
      title: "Signals",
      value: formatCompact(summary.source_count),
    },
    {
      note: "Engagement index",
      title: "Evidence",
      value: formatCompact(totalEngagement.value),
    },
  ];
}

function lineOption(points: AnalyticsPoint[]) {
  return {
    grid: { top: 16, right: 10, bottom: 22, left: 34 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: points.map((point) => formatShortDate(point.date)),
      axisLine: { lineStyle: { color: "#e5e9f2" } },
      axisLabel: { color: "#6d768c", fontSize: 10 },
    },
    yAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "#eef2fb" } },
      axisLabel: { color: "#6d768c", fontSize: 10 },
    },
    series: [
      {
        type: "line",
        smooth: true,
        data: points.map((point) => point.contents),
        symbolSize: 6,
        lineStyle: { width: 3, color: "#3157d5" },
        itemStyle: { color: "#3157d5" },
        areaStyle: { color: "rgba(49, 87, 213, 0.08)" },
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
  return `${positive ? "+" : ""}${formatNumber(delta)}${kpi.delta_points == null ? "%" : " pp"} vs previous period`;
}

function formatLabel(value: string) {
  const cleaned = (value || "Tidak diketahui").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  if (!cleaned) {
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
    compactDisplay: "short",
    maximumFractionDigits: 1,
    notation: "compact",
  }).format(Number(value) || 0);
}

function formatShortDate(value: string) {
  if (!value) {
    return "";
  }
  return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short" }).format(new Date(value));
}
