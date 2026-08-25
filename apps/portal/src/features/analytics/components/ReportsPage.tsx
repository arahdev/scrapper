import { Button, Card, Col, Descriptions, Row, Space, Table, Typography } from "antd";
import { DownloadOutlined, FileTextOutlined } from "@ant-design/icons";

import type { AnalyticsOverview } from "@/lib/api/types";

import { formatLabel, formatNumber, formatPercent, formatShortDate } from "../formatters";

export function ReportsPage({ overview }: { overview: AnalyticsOverview }) {
  const kpis = Object.fromEntries(overview.kpis.map((item) => [item.key, item.value]));

  const downloadCsv = () => {
    const rows = [
      ["Metric", "Value"],
      ...overview.kpis.map((item) => [item.label, String(item.value)]),
      [],
      ["Date", "Contents", "Relevant", "Comments", "Engagement", "Likes", "Views"],
      ...overview.content_volume.map((point) => [
        point.date,
        String(point.contents),
        String(point.relevant),
        String(point.comments),
        String(point.engagement),
        String(point.likes),
        String(point.views),
      ]),
    ];
    downloadText("social-intelligence-report.csv", rows.map((row) => row.map(csvCell).join(",")).join("\n"), "text/csv");
  };

  const downloadJson = () => {
    downloadText("social-intelligence-report.json", JSON.stringify(overview, null, 2), "application/json");
  };

  return (
    <div className="reports-page">
      <Card
        className="page-card report-hero-card"
        title={
          <Space>
            <FileTextOutlined />
            Laporan Analytics
          </Space>
        }
        extra={
          <Space wrap>
            <Button icon={<DownloadOutlined />} onClick={downloadCsv}>
              CSV
            </Button>
            <Button type="primary" icon={<DownloadOutlined />} onClick={downloadJson}>
              JSON
            </Button>
          </Space>
        }
      >
        <Row gutter={[16, 16]}>
          <Col xs={24} md={12}>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="Periode">
                {formatShortDate(overview.filters.date_from)} - {formatShortDate(overview.filters.date_to)}
              </Descriptions.Item>
              <Descriptions.Item label="Total Content">{formatNumber(kpis.total_content ?? 0)}</Descriptions.Item>
              <Descriptions.Item label="Relevant Content">{formatNumber(kpis.relevant_content ?? 0)}</Descriptions.Item>
              <Descriptions.Item label="Relevance Rate">{formatPercent(kpis.relevance_rate ?? 0)}</Descriptions.Item>
              <Descriptions.Item label="Total Engagement">{formatNumber(kpis.total_engagement ?? 0)}</Descriptions.Item>
            </Descriptions>
          </Col>
          <Col xs={24} md={12}>
            <Typography.Paragraph className="report-summary">
              Topik terbesar pada filter ini adalah{" "}
              <strong>{formatLabel(overview.topic_distribution[0]?.label ?? "Tidak diketahui")}</strong> dengan distribusi{" "}
              <strong>{formatPercent(overview.topic_distribution[0]?.percent ?? 0)}</strong>. Cakupan AI saat ini{" "}
              <strong>{formatPercent(overview.enrichment_coverage.coverage_rate)}</strong> dari{" "}
              <strong>{formatNumber(overview.enrichment_coverage.total)}</strong> konten.
            </Typography.Paragraph>
          </Col>
        </Row>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} md={12}>
          <Card title="Distribusi Topik" className="page-card">
            <Table
              rowKey="label"
              size="small"
              pagination={false}
              dataSource={overview.topic_distribution}
              columns={[
                { title: "Topik", dataIndex: "label", render: formatLabel },
                { title: "Content", dataIndex: "value", render: formatNumber },
                { title: "Distribusi", dataIndex: "percent", render: formatPercent },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card title="Top Entities" className="page-card">
            <Table
              rowKey="label"
              size="small"
              pagination={false}
              dataSource={overview.top_entities}
              columns={[
                { title: "Entity", dataIndex: "label", render: formatLabel },
                { title: "Content", dataIndex: "value", render: formatNumber },
                { title: "Distribusi", dataIndex: "percent", render: formatPercent },
              ]}
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
}

function downloadText(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function csvCell(value: string) {
  return `"${value.replace(/"/g, '""')}"`;
}
