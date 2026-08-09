import { Button, Card, Space, Typography } from "antd";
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

type LandingPageProps = {
  isAuthenticated: boolean;
  navigate: (path: string, options?: { replace?: boolean }) => void;
};

const topics = [
  ["Pelayanan Publik", 28],
  ["Transportasi", 21],
  ["Kebijakan Pemerintah", 17],
  ["Ekonomi", 14],
  ["Pendidikan", 11],
] as const;

const entities = [
  ["Kementerian Perhubungan", "2.842 mentions", "+24%"],
  ["Jasa Marga", "2.153 mentions", "+18%"],
  ["Dirjen Dukcapil", "1.476 mentions", "-6%"],
  ["Bank Indonesia", "1.231 mentions", "+9%"],
  ["BPJS Kesehatan", "1.102 mentions", "+12%"],
];

export default function LandingPage({ isAuthenticated, navigate }: LandingPageProps) {
  const loginTarget = isAuthenticated ? "/analytics" : "/login";

  return (
    <div className="public-page">
      <header className="public-topbar">
        <button className="brand-button" onClick={() => navigate("/")}>
          <span className="brand-mark">m</span>
          <span>Social Intelligence</span>
        </button>
        <nav>
          <a className="active" href="#home">
            Home
          </a>
          <a href="#features">Features</a>
          <a href="#about">About</a>
        </nav>
        <Button type="primary" icon={<GoogleOutlined />} onClick={() => navigate(loginTarget)}>
          {isAuthenticated ? "Buka Analytics" : "Masuk dengan Google"}
        </Button>
      </header>

      <main>
        <section className="hero-section" id="home">
          <div className="hero-copy">
            <span className="hero-pill">AI-Powered Social Media Intelligence</span>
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
            <p className="security-note">
              <SafetyOutlined /> Aman, privasi terjaga, dan data Anda terlindungi.
            </p>
          </div>

          <Card className="hero-preview" title="Ringkasan Percakapan" extra="7 Hari Terakhir">
            <div className="mention-row">
              <div>
                <span>Total Mentions</span>
                <strong>24.562</strong>
                <em>+18,6%</em>
                <small>vs 7 hari sebelumnya</small>
              </div>
              <ReactECharts className="mini-chart" option={lineOption()} />
            </div>
            <div className="preview-grid">
              <Card size="small" title="Sentimen">
                <ReactECharts className="donut-chart" option={sentimentOption()} />
              </Card>
              <Card size="small" title="Topik Populer">
                <TopicBars />
              </Card>
            </div>
          </Card>
        </section>

        <section className="stat-strip" id="features">
          <StatCard icon={<CommentOutlined />} value="24K+" title="Konten Dianalisis" note="Total percakapan yang telah dianalisis" />
          <StatCard icon={<GlobalOutlined />} value="20+" title="Sumber Dipantau" note="Platform dan kanal media sosial" success />
          <StatCard icon={<NumberOutlined />} value="15" title="Kategori Topik" note="Klasifikasi topik dengan AI" warning />
          <StatCard icon={<ReloadOutlined />} value="Diperbarui Berkala" title="" note="Data diperbarui otomatis" info />
        </section>

        <section className="insight-panel" id="about">
          <Typography.Title level={2}>Sekilas Insight</Typography.Title>
          <div className="insight-grid">
            <Card title="Tren Percakapan">
              <ReactECharts className="panel-chart" option={lineOption()} />
            </Card>
            <Card title="Distribusi Topik">
              <TopicBars />
            </Card>
            <Card title="Top Entities" extra={<a onClick={() => navigate(loginTarget)}>Lihat semua</a>}>
              <div className="entity-list">
                {entities.map(([name, count, delta]) => (
                  <div key={name}>
                    <span>{name}</span>
                    <b>{count}</b>
                    <em className={delta.startsWith("-") ? "down" : ""}>{delta}</em>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </section>

        <section className="workflow-section">
          <Typography.Title level={2}>Cara Kerja Social Intelligence</Typography.Title>
          <div className="workflow-grid">
            <Workflow icon={<ShareAltOutlined />} title="1. Crawling" note="Memantau berbagai sumber media sosial secara real-time." />
            <Workflow icon={<SafetyOutlined />} title="2. AI Enrichment" note="Mengklasifikasikan topik, entity, lokasi, dan relevansi." />
            <Workflow icon={<BarChartOutlined />} title="3. Analytics" note="Insight disajikan dalam visualisasi yang mudah dipahami." />
          </div>
        </section>
      </main>

      <footer className="public-footer">
        <div>
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">m</span>
            <span>Social Intelligence</span>
          </button>
          <p>Platform analisis percakapan sosial dengan kecerdasan AI.</p>
        </div>
        <div>
          <strong>Privasi & Keamanan</strong>
          <p>Kami menjaga keamanan data dan privasi pengguna sesuai standar terbaik.</p>
        </div>
      </footer>
    </div>
  );
}

function StatCard({
  icon,
  info,
  note,
  success,
  title,
  value,
  warning,
}: {
  icon: ReactNode;
  info?: boolean;
  note: string;
  success?: boolean;
  title: string;
  value: string;
  warning?: boolean;
}) {
  const className = success ? "success" : warning ? "warning" : info ? "info" : "";
  return (
    <Card className={`stat-card ${className}`}>
      <span>{icon}</span>
      <div>
        <strong>{value}</strong>
        {title ? <b>{title}</b> : null}
        <p>{note}</p>
      </div>
    </Card>
  );
}

function TopicBars() {
  return (
    <div className="bar-list">
      {topics.map(([name, value], index) => (
        <div key={name}>
          <span>{name}</span>
          <i>
            <b style={{ width: `${value * 3}%`, background: ["#2563eb", "#3b82f6", "#6366f1", "#7c3aed", "#a855f7"][index] }} />
          </i>
          <em>{value}%</em>
        </div>
      ))}
    </div>
  );
}

function Workflow({ icon, note, title }: { icon: ReactNode; note: string; title: string }) {
  return (
    <Card className="workflow-card">
      <span>{icon}</span>
      <div>
        <strong>{title}</strong>
        <p>{note}</p>
      </div>
    </Card>
  );
}

function lineOption() {
  const data = [1200, 2500, 3200, 2900, 3800, 4800, 3200, 3500, 3900, 2400, 2800, 3600, 4400, 4100, 5600];
  return {
    grid: { top: 16, right: 10, bottom: 22, left: 34 },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: ["12 Mei", "13 Mei", "14 Mei", "15 Mei", "16 Mei", "17 Mei", "18 Mei"],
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
        data,
        symbolSize: 6,
        lineStyle: { width: 3, color: "#2563eb" },
        itemStyle: { color: "#2563eb" },
        areaStyle: { color: "rgba(37, 99, 235, 0.08)" },
      },
    ],
  };
}

function sentimentOption() {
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
          { name: "Positif", value: 62, itemStyle: { color: "#16b86a" } },
          { name: "Netral", value: 23, itemStyle: { color: "#cbd5e1" } },
          { name: "Negatif", value: 15, itemStyle: { color: "#ef4444" } },
        ],
      },
    ],
  };
}
