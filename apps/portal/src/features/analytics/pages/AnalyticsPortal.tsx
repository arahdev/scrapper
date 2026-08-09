import { useEffect, useMemo, useState } from "react";
import {
  Avatar,
  Button,
  Card,
  Checkbox,
  Input,
  Select,
  Skeleton,
  Space,
  Table,
  Typography,
  message,
} from "antd";
import {
  BankOutlined,
  DatabaseOutlined,
  EnvironmentOutlined,
  HomeOutlined,
  LogoutOutlined,
  NumberOutlined,
  ReloadOutlined,
  SafetyOutlined,
  SearchOutlined,
  SettingOutlined,
  UsergroupAddOutlined,
} from "@ant-design/icons";
import type { ReactNode } from "react";
import ReactECharts from "echarts-for-react";

import { getAnalyticsOverview, type AnalyticsQuery } from "@/lib/api/analytics";
import type {
  AnalyticsKpi,
  AnalyticsOverview,
  AnalyticsPoint,
  BreakdownItem,
  EnrichmentCoverage,
  PortalUser,
  SourceAccountItem,
  TopicTrendSeries,
} from "@/lib/api/types";

type AnalyticsPortalProps = {
  activePath: string;
  currentUser: PortalUser;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onLogout: () => Promise<void>;
};

const navItems = [
  ["/analytics", "Overview", <HomeOutlined />],
  ["/analytics/topics", "Topics", <NumberOutlined />],
  ["/analytics/entities", "Entities", <UsergroupAddOutlined />],
  ["/analytics/locations", "Locations", <EnvironmentOutlined />],
  ["/analytics/sources", "Sources", <DatabaseOutlined />],
  ["/analytics/reports", "Reports", <BankOutlined />],
] as const;

const defaultQuery: AnalyticsQuery = {
  dateRange: "7",
  platform: "",
  topic: "",
  entity: "",
  location: "",
  search: "",
};

export default function AnalyticsPortal({ activePath, currentUser, navigate, onLogout }: AnalyticsPortalProps) {
  const [query, setQuery] = useState<AnalyticsQuery>(defaultQuery);
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [logoutLoading, setLogoutLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getAnalyticsOverview(query)
      .then((response) => {
        if (!cancelled) {
          setOverview(response);
        }
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Analytics gagal dimuat.");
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
  }, [query]);

  const pageTitle = useMemo(() => navItems.find(([path]) => path === activePath)?.[1] ?? "Overview", [activePath]);

  const resetFilters = () => setQuery(defaultQuery);

  const handleLogout = async () => {
    setLogoutLoading(true);
    try {
      await onLogout();
      navigate("/", { replace: true });
    } catch (logoutError) {
      message.error(logoutError instanceof Error ? logoutError.message : "Logout gagal.");
    } finally {
      setLogoutLoading(false);
    }
  };

  return (
    <div className="analytics-app">
      <aside className="analytics-sidebar">
        <button className="brand-button" onClick={() => navigate("/")}>
          <span className="brand-mark">m</span>
          <span>Social Intelligence</span>
        </button>

        <nav className="portal-menu">
          {navItems.map(([path, label, icon]) => (
            <button key={path} className={activePath === path ? "active" : ""} onClick={() => navigate(path)}>
              {icon}
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-spacer" />

        <div className="profile-panel">
          <Avatar src={currentUser.picture_url} size={42}>
            {(currentUser.name || currentUser.email).slice(0, 1).toUpperCase()}
          </Avatar>
          <div>
            <strong>{currentUser.name || currentUser.display_name || currentUser.email}</strong>
            <span>{currentUser.role}</span>
          </div>
        </div>
        <button className="sidebar-action">
          <SettingOutlined />
          <span>Pengaturan</span>
        </button>
        <button className="sidebar-action danger" onClick={handleLogout} disabled={logoutLoading}>
          <LogoutOutlined />
          <span>Keluar</span>
        </button>
      </aside>

      <main className="analytics-content">
        <header className="analytics-header">
          <Typography.Title level={1}>{pageTitle === "Overview" ? "Analytics Overview" : pageTitle}</Typography.Title>
          <Input
            prefix={<SearchOutlined />}
            placeholder="Cari caption, entity, event, lokasi..."
            value={query.search}
            onChange={(event) => setQuery((current) => ({ ...current, search: event.target.value }))}
            onPressEnter={(event) => setQuery((current) => ({ ...current, search: event.currentTarget.value }))}
          />
          <span className="updated-label">
            <ReloadOutlined /> Diperbarui berkala
          </span>
          <Avatar src={currentUser.picture_url} />
        </header>

        <section className="filter-grid">
          <FilterSelect
            label="Date Range"
            value={query.dateRange}
            onChange={(value) => setQuery((current) => ({ ...current, dateRange: value }))}
            options={[
              { value: "7", label: "7 Hari Terakhir" },
              { value: "14", label: "14 Hari Terakhir" },
              { value: "30", label: "30 Hari Terakhir" },
            ]}
          />
          <FilterSelect
            label="Platform"
            value={query.platform}
            onChange={(value) => setQuery((current) => ({ ...current, platform: value }))}
            options={[{ value: "", label: "Semua Platform" }, ...(overview?.options.platforms ?? []).map(toOption)]}
          />
          <FilterSelect
            label="Topic"
            value={query.topic}
            onChange={(value) => setQuery((current) => ({ ...current, topic: value }))}
            options={[{ value: "", label: "Semua Topik" }, ...(overview?.options.topics ?? []).map(toOption)]}
          />
          <FilterSelect
            label="Main Entity"
            value={query.entity}
            onChange={(value) => setQuery((current) => ({ ...current, entity: value }))}
            options={[{ value: "", label: "Semua Entity" }, ...(overview?.options.entities ?? []).map(toOption)]}
          />
          <FilterSelect
            label="Location"
            value={query.location}
            onChange={(value) => setQuery((current) => ({ ...current, location: value }))}
            options={[{ value: "", label: "Semua Lokasi" }, ...(overview?.options.locations ?? []).map(toOption)]}
          />
          <Button icon={<ReloadOutlined />} onClick={resetFilters}>
            Reset Filter
          </Button>
        </section>

        {loading && !overview ? <DashboardSkeleton /> : null}
        {error ? (
          <Card className="state-card">
            <Typography.Title level={3}>Dashboard belum bisa dimuat</Typography.Title>
            <Typography.Paragraph>{error}</Typography.Paragraph>
            <Button type="primary" onClick={() => setQuery((current) => ({ ...current }))}>
              Retry
            </Button>
          </Card>
        ) : null}
        {overview ? <AnalyticsContent activePath={activePath} overview={overview} /> : null}
      </main>
    </div>
  );
}

function FilterSelect({
  label,
  onChange,
  options,
  value,
}: {
  label: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
  value: string;
}) {
  return (
    <label className="filter-select">
      <span>{label}</span>
      <Select value={value} options={options} onChange={onChange} />
    </label>
  );
}

function AnalyticsContent({ activePath, overview }: { activePath: string; overview: AnalyticsOverview }) {
  if (activePath !== "/analytics") {
    return <DimensionPage activePath={activePath} overview={overview} />;
  }

  return (
    <>
      <section className="kpi-grid">
        {overview.kpis.map((kpi) => (
          <KpiCard key={kpi.key} kpi={kpi} />
        ))}
      </section>

      <section className="dashboard-grid">
        <Card className="span-3" title="Content Volume Over Time" extra={<SegmentedTabs />}>
          <ReactECharts className="dashboard-chart" option={lineOption(overview.content_volume, "contents", "#2563eb")} />
        </Card>
        <Card className="span-2" title="Topic Distribution">
          <BarList items={overview.topic_distribution} />
        </Card>
        <Card className="span-3" title="Topic Trend Over Time (Top 5)">
          <ReactECharts className="dashboard-chart" option={topicTrendOption(overview.topic_trend)} />
        </Card>
        <Card className="span-2" title="Top Main Entities">
          <BarList items={overview.top_entities} valueKey="value" />
        </Card>
        <Card className="span-2" title="Top Locations">
          <BarList items={overview.top_locations} />
        </Card>
        <Card className="span-3" title="Top Source Accounts">
          <SourceTable items={overview.top_sources} />
        </Card>
        <Card className="span-2" title="AI Enrichment Coverage">
          <Coverage coverage={overview.enrichment_coverage} />
        </Card>
        <Card className="span-4" title="Engagement Over Time" extra={<EngagementToggles />}>
          <ReactECharts className="dashboard-chart" option={engagementOption(overview.engagement_over_time)} />
        </Card>
      </section>
    </>
  );
}

function DimensionPage({ activePath, overview }: { activePath: string; overview: AnalyticsOverview }) {
  if (activePath.endsWith("/topics")) {
    return <Card title="Topics" className="page-card"><BarList items={overview.topic_distribution} valueKey="value" /></Card>;
  }
  if (activePath.endsWith("/entities")) {
    return <Card title="Entities" className="page-card"><BarList items={overview.top_entities} valueKey="value" /></Card>;
  }
  if (activePath.endsWith("/locations")) {
    return <Card title="Locations" className="page-card"><BarList items={overview.top_locations} valueKey="value" /></Card>;
  }
  if (activePath.endsWith("/sources")) {
    return <Card title="Sources" className="page-card"><SourceTable items={overview.top_sources} /></Card>;
  }
  return (
    <Card title="Reports" className="page-card">
      <div className="empty-state">Belum ada laporan terjadwal untuk filter ini.</div>
    </Card>
  );
}

function KpiCard({ kpi }: { kpi: AnalyticsKpi }) {
  const delta = kpi.delta_points ?? kpi.delta_percent ?? 0;
  const positive = delta >= 0;
  return (
    <Card className="kpi-card">
      <span className={`kpi-icon ${kpi.key}`}>{kpiIcon(kpi.key)}</span>
      <div>
        <small>{kpi.label}</small>
        <strong>{kpi.key === "relevance_rate" ? `${formatNumber(kpi.value)}%` : formatNumber(kpi.value)}</strong>
        <em className={positive ? "" : "down"}>
          {positive ? "+" : ""}
          {formatNumber(delta)}
          {kpi.delta_points == null ? "%" : " pp"}
        </em>
        <p>vs 7 hari sebelumnya</p>
      </div>
    </Card>
  );
}

function BarList({ items, valueKey = "percent" }: { items: BreakdownItem[]; valueKey?: "percent" | "value" }) {
  if (!items.length) {
    return <div className="empty-state">Tidak ada data untuk filter ini.</div>;
  }
  const maxValue = Math.max(...items.map((item) => item[valueKey]), 1);
  return (
    <div className="bar-list dashboard-bars">
      {items.map((item, index) => (
        <div key={item.label}>
          <span>{item.label}</span>
          <i>
            <b
              style={{
                width: `${Math.max(6, (item[valueKey] / maxValue) * 100)}%`,
                background: ["#2563eb", "#3b82f6", "#6366f1", "#7c3aed", "#a855f7"][index % 5],
              }}
            />
          </i>
          <em>{valueKey === "percent" ? `${formatNumber(item.percent)}%` : formatNumber(item.value)}</em>
        </div>
      ))}
    </div>
  );
}

function SourceTable({ items }: { items: SourceAccountItem[] }) {
  return (
    <Table
      rowKey="account"
      size="small"
      pagination={false}
      dataSource={items}
      columns={[
        { title: "Account", dataIndex: "account" },
        { title: "Content", dataIndex: "content", render: formatNumber },
        { title: "Relevant", dataIndex: "relevant", render: formatNumber },
        { title: "Rate", dataIndex: "relevance_rate", render: (value: number) => `${formatNumber(value)}%` },
        { title: "Engagement", dataIndex: "engagement", render: formatNumber },
      ]}
    />
  );
}

function Coverage({ coverage }: { coverage: EnrichmentCoverage }) {
  return (
    <div className="coverage-box">
      <ReactECharts
        className="coverage-chart"
        option={{
          series: [
            {
              type: "pie",
              radius: ["58%", "78%"],
              label: { show: false },
              data: [
                { name: "Relevant", value: coverage.relevant, itemStyle: { color: "#16b86a" } },
                { name: "Skipped", value: coverage.skipped, itemStyle: { color: "#cbd5e1" } },
                { name: "Pending", value: coverage.pending, itemStyle: { color: "#f59e0b" } },
              ],
            },
          ],
          graphic: [
            {
              type: "text",
              left: "center",
              top: "42%",
              style: {
                text: `${formatNumber(coverage.coverage_rate)}%\nTercakup`,
                textAlign: "center",
                fill: "#111832",
                fontSize: 16,
                fontWeight: 800,
              },
            },
          ],
        }}
      />
      <div className="coverage-list">
        <span><i className="green" />Relevant <b>{formatNumber(coverage.relevant)}</b></span>
        <span><i />Skipped / Tidak Relevan <b>{formatNumber(coverage.skipped)}</b></span>
        <span><i className="orange" />Pending <b>{formatNumber(coverage.pending)}</b></span>
      </div>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <>
      <section className="kpi-grid">
        {Array.from({ length: 5 }).map((_, index) => <Card key={index}><Skeleton active paragraph={{ rows: 2 }} /></Card>)}
      </section>
      <section className="dashboard-grid">
        {Array.from({ length: 6 }).map((_, index) => <Card key={index} className="span-2"><Skeleton active /></Card>)}
      </section>
    </>
  );
}

function SegmentedTabs() {
  return (
    <div className="mini-tabs">
      <button className="active">Contents</button>
      <button>Comments</button>
      <button>Engagement</button>
    </div>
  );
}

function EngagementToggles() {
  return (
    <Space size={14}>
      <Checkbox checked>Likes</Checkbox>
      <Checkbox checked>Comments</Checkbox>
      <Checkbox checked>Views</Checkbox>
    </Space>
  );
}

function lineOption(points: AnalyticsPoint[], key: keyof AnalyticsPoint, color: string) {
  return {
    grid: { top: 18, right: 14, bottom: 28, left: 42 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: points.map((point) => formatShortDate(point.date)),
      axisLabel: { color: "#66708b" },
      axisLine: { lineStyle: { color: "#dfe7f6" } },
    },
    yAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "#edf2fb" } },
      axisLabel: { color: "#66708b" },
    },
    series: [
      {
        type: "line",
        smooth: true,
        data: points.map((point) => Number(point[key]) || 0),
        symbolSize: 7,
        lineStyle: { color, width: 3 },
        itemStyle: { color },
        areaStyle: { color: "rgba(37, 99, 235, 0.08)" },
      },
    ],
  };
}

function topicTrendOption(series: TopicTrendSeries[]) {
  const colors = ["#2563eb", "#7c3aed", "#16a34a", "#f59e0b", "#db2777"];
  const dates = series[0]?.points.map((point) => formatShortDate(point.date)) ?? [];
  return {
    color: colors,
    grid: { top: 34, right: 16, bottom: 28, left: 42 },
    tooltip: { trigger: "axis" },
    legend: { top: 0, textStyle: { color: "#66708b", fontSize: 10 } },
    xAxis: { type: "category", boundaryGap: false, data: dates, axisLabel: { color: "#66708b" } },
    yAxis: { type: "value", splitLine: { lineStyle: { color: "#edf2fb" } }, axisLabel: { color: "#66708b" } },
    series: series.map((item) => ({
      name: item.topic,
      type: "line",
      smooth: true,
      symbolSize: 5,
      data: item.points.map((point) => point.contents),
    })),
  };
}

function engagementOption(points: AnalyticsPoint[]) {
  return {
    color: ["#2563eb", "#7c3aed", "#16a34a"],
    grid: { top: 18, right: 16, bottom: 28, left: 42 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", boundaryGap: false, data: points.map((point) => formatShortDate(point.date)), axisLabel: { color: "#66708b" } },
    yAxis: { type: "value", splitLine: { lineStyle: { color: "#edf2fb" } }, axisLabel: { color: "#66708b" } },
    series: [
      { name: "Likes", type: "line", smooth: true, data: points.map((point) => point.likes) },
      { name: "Comments", type: "line", smooth: true, data: points.map((point) => point.comments) },
      { name: "Views", type: "line", smooth: true, data: points.map((point) => point.views) },
    ],
  };
}

function kpiIcon(key: string) {
  const icons: Record<string, ReactNode> = {
    total_content: <NumberOutlined />,
    relevant_content: <SafetyOutlined />,
    relevance_rate: <ReloadOutlined />,
    total_comments: <UsergroupAddOutlined />,
    total_engagement: <HomeOutlined />,
  };
  return icons[key] ?? <NumberOutlined />;
}

function toOption(value: string) {
  return { value, label: value };
}

function formatNumber(value: number | string) {
  return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(Number(value) || 0);
}

function formatShortDate(value: string) {
  return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short" }).format(new Date(value));
}
