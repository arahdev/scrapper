import { useEffect, useMemo, useState } from "react";
import { Button, Card, Col, Empty, Flex, Layout, List, Progress, Row, Space, Tag, Tooltip, Typography } from "antd";
import type { ReactNode } from "react";
import {
  AlertOutlined,
  ArrowRightOutlined,
  CheckCircleOutlined,
  CommentOutlined,
  EnvironmentOutlined,
  FileSearchOutlined,
  GoogleOutlined,
  MenuOutlined,
  MoonOutlined,
  SunOutlined,
} from "@ant-design/icons";
import ReactECharts from "echarts-for-react";

import { PortalDrawer } from "@/app/components/PortalOverlays";
import SocialIntelligenceIcon from "@/app/SocialIntelligenceIcon";
import { useThemeMode } from "@/app/providers/ThemeModeProvider";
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
    copy: "Temukan issue aktif, issue yang meningkat cepat, timeline kejadian, serta konten yang membentuk percakapan.",
    icon: <AlertOutlined />,
    title: "Trending Issues",
  },
  {
    copy: "Lihat wilayah yang paling banyak disebut dan telusuri konteks dari provinsi hingga area yang lebih spesifik.",
    icon: <EnvironmentOutlined />,
    title: "Geographic Insight",
  },
  {
    copy: "Pahami sentiment, emotion, discussion themes, dan komentar representatif dalam konteks issue yang sama.",
    icon: <CommentOutlined />,
    title: "Issue Conversation Intelligence",
  },
  {
    copy: "Drill down dari angka agregat menuju content sumber dan komentar aktual yang mendukung insight.",
    icon: <FileSearchOutlined />,
    title: "Content Intelligence",
  },
];

const processSteps = [
  ["Collect", "Data Collection", "Konten dan komentar dikumpulkan dari target platform berdasarkan konfigurasi crawler."],
  ["Understand", "AI Enrichment", "Konten diperkaya dengan topic, entity, event, location, sentiment, emotion, dan embedding."],
  ["Detect", "Issue Intelligence", "Sistem membentuk issue, lifecycle, timeline, serta keterkaitan antar content dan event."],
  ["Explore", "Insight Portal", "Pengguna mengeksplorasi issue, wilayah, percakapan publik, content, dan comments."],
];

export default function LandingPage({ isAuthenticated, navigate }: LandingPageProps) {
  const { mode, toggleMode } = useThemeMode();
  const loginTarget = isAuthenticated ? "/analytics" : "/login";
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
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
  const previewStats = useMemo(() => buildPreviewStats(data), [data]);
  const closeMobileMenu = () => setMobileMenuOpen(false);
  const navigateFromMobileMenu = (path: string) => {
    closeMobileMenu();
    navigate(path);
  };

  return (
    <Layout className="public-page si-landing">
      <Layout.Header className="public-topbar">
        <Flex className="public-topbar-inner" align="center" gap={24} wrap>
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">
              <SocialIntelligenceIcon aria-hidden="true" focusable="false" />
            </span>
            <span>Social Intelligence</span>
          </button>
          <nav className="public-nav">
            <a href="#capabilities">Fitur</a>
            <a href="#preview">Preview</a>
            <a href="#process">Cara Kerja</a>
            <a href="#about">Tentang</a>
          </nav>
          <div className="public-actions">
            <Tooltip title={mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode"}>
              <Button
                className="public-theme-button"
                shape="circle"
                icon={mode === "light" ? <MoonOutlined /> : <SunOutlined />}
                onClick={toggleMode}
                aria-label={mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode"}
              />
            </Tooltip>
            <Button className="public-preview-button" href="#preview">
              Lihat Platform
            </Button>
            <Button className="public-login-button" type="primary" onClick={() => navigate(loginTarget)}>
              {isAuthenticated ? "Open Portal" : "Masuk"}
            </Button>
            <Button
              className="public-menu-button"
              icon={<MenuOutlined />}
              aria-label="Buka menu"
              onClick={() => setMobileMenuOpen(true)}
            />
          </div>
        </Flex>
      </Layout.Header>

      <PortalDrawer
        className="public-mobile-drawer"
        title="Social Intelligence"
        placement="right"
        width={300}
        open={mobileMenuOpen}
        onClose={closeMobileMenu}
      >
        <nav className="mobile-drawer-nav" aria-label="Mobile landing navigation">
          <a href="#capabilities" onClick={closeMobileMenu}>Fitur</a>
          <a href="#preview" onClick={closeMobileMenu}>Preview</a>
          <a href="#process" onClick={closeMobileMenu}>Cara Kerja</a>
          <a href="#about" onClick={closeMobileMenu}>Tentang</a>
          <button type="button" onClick={toggleMode}>
            {mode === "light" ? <MoonOutlined /> : <SunOutlined />}
            <span>{mode === "light" ? "Dark mode" : "Light mode"}</span>
          </button>
        </nav>
        <div className="mobile-drawer-actions">
          <Button href="#preview" onClick={closeMobileMenu} block>
            Lihat Platform
          </Button>
          <Button type="primary" onClick={() => navigateFromMobileMenu(loginTarget)} block>
            {isAuthenticated ? "Open Portal" : "Masuk"}
          </Button>
        </div>
      </PortalDrawer>

      <Layout.Content>
        <section className="hero-section si-hero" id="home">
          <Row className="hero-row" gutter={[{ xs: 0, sm: 0, md: 0, xl: 52 }, 32]} align="middle">
            <Col xs={24} xl={12}>
              <div className="hero-copy">
                <span className="eyebrow">Social Intelligence</span>
                <Typography.Title>Memahami percakapan publik, dari data menjadi insight.</Typography.Title>
                <Typography.Paragraph>
                  Pantau isu yang sedang berkembang, lokasi percakapan, respons publik, serta konten yang mendorong engagement dari
                  berbagai platform sosial.
                </Typography.Paragraph>
                <Space size={12} wrap>
                  <Button type="primary" size="large" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
                    Masuk dengan Google
                  </Button>
                  <Button size="large" icon={<ArrowRightOutlined />} href="#preview">
                    Lihat Preview Portal
                  </Button>
                </Space>
                <Typography.Text className="security-note">
                  Akses portal memerlukan autentikasi. Login Google sudah terhubung dengan sistem existing.
                </Typography.Text>
              </div>
            </Col>
            <Col xs={24} xl={12}>
              <HeroPortalPreview />
            </Col>
          </Row>
        </section>

        <div className="si-trust-strip">
          {["Social Media", "AI Enrichment", "Issue Detection", "Geo Intelligence"].map((label) => (
            <span key={label}>{label}</span>
          ))}
        </div>

        <LandingSection
          id="capabilities"
          eyebrow="What You Can Discover"
          title="Satu portal untuk memahami apa yang sedang terjadi."
          subtitle="Fokus pada insight yang berguna, bukan kompleksitas teknis pipeline di belakangnya."
        >
          <Row className="features" gutter={[16, 16]}>
            {capabilities.map((item) => (
              <Col key={item.title} xs={24} md={12} lg={6}>
                <FeatureCard {...item} />
              </Col>
            ))}
          </Row>
        </LandingSection>

        <LandingSection
          id="preview"
          className="si-product-section"
          eyebrow="Product Preview"
          title="Bukan hanya dashboard. Sebuah intelligence workspace."
          subtitle="Setiap insight dapat ditelusuri sampai ke issue, content, dan komentar sumber."
        >
          <Row className="si-preview-workspace" gutter={[20, 20]}>
            <Col xs={24} lg={14}>
              <div className="si-workspace-card si-overview-preview">
              <Flex justify="space-between" align="center" gap={12} wrap>
                <div>
                  <Typography.Text strong>Intelligence Overview</Typography.Text><br></br>
                  <small>Last 7 Days</small>
                </div>
                <Tag>Updated 3 min ago</Tag>
              </Flex>
              <Row className="si-overview-kpis" gutter={[12, 12]}>
                {previewStats.map((stat) => (
                  <Col key={stat.title} xs={24} sm={12} xl={6}>
                    <div className="si-overview-kpi">
                      <span>{stat.title}</span>
                      <strong>{stat.value}</strong>
                      <small>{stat.note}</small>
                    </div>
                  </Col>
                ))}
                <Col xs={24} sm={12} xl={6}>
                  <div className="si-overview-kpi">
                    <span>Comments Analyzed</span>
                    <strong>{formatCompact(data.enrichment_coverage.total || 428000)}</strong>
                    <small>+24%</small>
                  </div>
                </Col>
              </Row>
              <div className="si-chart-panel">
                <Flex justify="space-between" align="center">
                  <Typography.Text strong>Conversation Trend</Typography.Text>
                  <small>Mentions · Comments · Engagement</small>
                </Flex>
                <ReactECharts className="si-preview-chart" option={lineOption(data.content_volume)} />
              </div>
              </div>
            </Col>

            <Col xs={24} lg={10}>
              <div className="si-workspace-card si-conversation-preview">
              <Tag>Issue Conversation Intelligence</Tag>
              <Typography.Title level={3}>Understand public reaction</Typography.Title>
              <Typography.Paragraph>
                Tidak hanya mengetahui apa yang sedang ramai, tetapi bagaimana publik meresponsnya.
              </Typography.Paragraph>
              <SentimentBars />
              <div className="si-emotion-tags">
                <span>Concern 34%</span>
                <span>Anger 27%</span>
                <span>Surprise 18%</span>
              </div>
              <Button className="full-width" type="primary" ghost onClick={() => navigate(loginTarget)}>
                Masuk untuk melihat seluruh insight
              </Button>
              </div>
            </Col>
          </Row>
        </LandingSection>

        <LandingSection
          id="process"
          eyebrow="How It Works"
          title="Dari percakapan sosial menjadi intelligence."
          subtitle="Pipeline kompleks di belakang layar, pengalaman sederhana di depan pengguna."
        >
          <Row className="process" gutter={[16, 16]}>
            {processSteps.map(([step, title, copy], index) => (
              <Col key={title} xs={24} md={12} lg={6}>
                <Card className="si-process-card">
                  <span>{String(index + 1).padStart(2, "0")} · {step}</span>
                  <Typography.Title level={3}>{title}</Typography.Title>
                  <Typography.Paragraph>{copy}</Typography.Paragraph>
                </Card>
              </Col>
            ))}
          </Row>
        </LandingSection>

        <section className="si-landing-cta" id="about">
          <div>
            <span className="eyebrow">Social Intelligence</span>
            <Typography.Title level={2}>Temukan insight dari percakapan publik.</Typography.Title>
            <Typography.Paragraph>Masuk dengan akun Google untuk mengakses portal intelligence.</Typography.Paragraph>
          </div>
          <Button size="large" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
            Masuk dengan Google
          </Button>
        </section>
      </Layout.Content>

      <Layout.Footer className="public-footer">
        <div className="footer-brand">
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">
              <SocialIntelligenceIcon aria-hidden="true" focusable="false" />
            </span>
            <span>Social Intelligence</span>
          </button>
          <Typography.Paragraph>
            Early detection, conversation understanding, geographic context, evidence tracing, and decision support for public
            social intelligence workflows.
          </Typography.Paragraph>
        </div>
        <div className="footer-links">
          <a href="#about">About</a>
          <a href="mailto:contact@arahdev.com">Contact</a>
          <a href="#disclaimer">Disclaimer</a>
          <a href="#privacy-policy">Privacy Policy</a>
        </div>
        <div className="footer-bottom">
          © 2026{" "}
          <a href="https://arahdev.com/" target="_blank" rel="noreferrer">
            Arahdev
          </a>{" "}
          - All rights reserved.
        </div>
      </Layout.Footer>
    </Layout>
  );
}

function LandingSection({
  children,
  className,
  eyebrow,
  id,
  subtitle,
  title,
}: {
  children: ReactNode;
  className?: string;
  eyebrow: string;
  id: string;
  subtitle: string;
  title: string;
}) {
  return (
    <section className={className ? `si-landing-section ${className}` : "si-landing-section"} id={id}>
      <div className="si-section-heading">
        <span className="eyebrow">{eyebrow}</span>
        <Typography.Title level={2}>{title}</Typography.Title>
        <Typography.Paragraph>{subtitle}</Typography.Paragraph>
      </div>
      {children}
    </section>
  );
}

function SentimentBars() {
  return (
    <div className="si-sentiment-bars">
      {[
        ["Positive", "24%", "positive"],
        ["Neutral", "51%", "neutral"],
        ["Negative", "25%", "negative"],
      ].map(([label, value, tone]) => (
        <div className="si-sentiment-row" key={label}>
          <span>{label}</span>
          <div>
            <i className={tone} style={{ width: value }} />
          </div>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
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

function HeroPortalPreview() {
  return (
    <div className="hero-preview preview-shell">
      <div className="preview-window">
        <div className="preview-top" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        <div className="preview-content">
          <div className="preview-heading">
            <div>
              <div>Overview</div>
              <strong>Apa yang sedang ramai?</strong>
            </div>
            <div className="badge">Last 7 Days</div>
          </div>

          <div className="mini-kpis">
            {[
              ["Active Issues", "37", "+5 new"],
              ["Contents Monitored", "18.4K", "+18%"],
              ["Comments Analyzed", "428K", "+24%"],
            ].map(([label, value, note]) => (
              <div className="mini-kpi" key={label}>
                <small>{label}</small>
                <strong>{value}</strong>
                <span>{note}</span>
              </div>
            ))}
          </div>

          <div className="mini-grid">
            <div className="mini-panel">
              <div className="mini-panel-label">Conversation Trend</div>
              <svg className="spark" viewBox="0 0 300 90" preserveAspectRatio="none" aria-hidden="true">
                <defs>
                  <linearGradient id="landingHeroFillA" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3457d5" stopOpacity=".25" />
                    <stop offset="100%" stopColor="#3457d5" stopOpacity="0" />
                  </linearGradient>
                </defs>
                <path
                  d="M0 75 C35 62,45 48,75 54 S120 28,145 38 S185 20,210 28 S255 12,300 18 L300 90 L0 90 Z"
                  fill="url(#landingHeroFillA)"
                />
                <path d="M0 75 C35 62,45 48,75 54 S120 28,145 38 S185 20,210 28 S255 12,300 18" fill="none" stroke="#3457d5" strokeWidth="3" />
              </svg>
            </div>
            <div className="mini-panel">
              <div className="mini-panel-label trending">Trending Issues</div>
              <div className="issue-row">
                <span className="issue-bullet" />
                <div>
                  <strong>Gempa M7,7 NTT</strong>
                  <div className="muted">2.8K content · ↑248%</div>
                </div>
              </div>
              <div className="issue-row">
                <span className="issue-bullet warning" />
                <div>
                  <strong>Kebakaran Makassar</strong>
                  <div className="muted">921 content · ↑84%</div>
                </div>
              </div>
              <div className="issue-row">
                <span className="issue-bullet success" />
                <div>
                  <strong>Paskibraka 2026</strong>
                  <div className="muted">517 content</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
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
