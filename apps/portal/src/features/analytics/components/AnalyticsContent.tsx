import { useState } from "react";
import { Card, Col, Row } from "antd";
import ReactECharts from "echarts-for-react";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { AnalyticsOverview } from "@/lib/api/types";

import { engagementOption, lineOption, topicTrendOption } from "../charts/options";
import { type EngagementMetric, type VolumeMetric, volumeMetricColors } from "../constants";
import { BarList } from "./BarList";
import { CoverageCard } from "./CoverageCard";
import { DimensionPage } from "./DimensionPage";
import { EngagementToggles, VolumeSegmented } from "./MetricControls";
import { KpiCard } from "./KpiCard";
import { SourceTable } from "./SourceTable";

export function AnalyticsContent({
  activePath,
  overview,
  query,
}: {
  activePath: string;
  overview: AnalyticsOverview;
  query: AnalyticsQuery;
}) {
  const [volumeMetric, setVolumeMetric] = useState<VolumeMetric>("contents");
  const [engagementMetrics, setEngagementMetrics] = useState<EngagementMetric[]>(["likes", "comments", "views"]);

  if (activePath !== "/analytics") {
    return <DimensionPage activePath={activePath} overview={overview} query={query} />;
  }

  return (
    <>
      <Row gutter={[16, 16]} className="kpi-row">
        {overview.kpis.map((kpi) => (
          <Col key={kpi.key} flex="1 0 220px">
            <KpiCard kpi={kpi} />
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]} className="dashboard-row">
        <Col xs={24} xxl={14}>
          <Card title="Content Volume Over Time" extra={<VolumeSegmented value={volumeMetric} onChange={setVolumeMetric} />}>
            <ReactECharts
              className="dashboard-chart"
              option={lineOption(overview.content_volume, volumeMetric, volumeMetricColors[volumeMetric])}
            />
          </Card>
        </Col>
        <Col xs={24} xxl={10}>
          <Card title="Topic Distribution">
            <BarList items={overview.topic_distribution} />
          </Card>
        </Col>
        <Col xs={24} xxl={14}>
          <Card title="Topic Trend Over Time (Top 5)">
            <ReactECharts className="dashboard-chart" option={topicTrendOption(overview.topic_trend)} />
          </Card>
        </Col>
        <Col xs={24} xxl={10}>
          <Card title="Top Main Entities">
            <BarList items={overview.top_entities} valueKey="value" />
          </Card>
        </Col>
        <Col xs={24} xxl={10}>
          <Card title="Top Locations">
            <BarList items={overview.top_locations} />
          </Card>
        </Col>
        <Col xs={24} xxl={14}>
          <Card title="Top Source Accounts">
            <SourceTable items={overview.top_sources} />
          </Card>
        </Col>
        <Col xs={24} xxl={10}>
          <Card title="AI Enrichment Coverage">
            <CoverageCard coverage={overview.enrichment_coverage} />
          </Card>
        </Col>
        <Col xs={24} xxl={14}>
          <Card title="Engagement Over Time" extra={<EngagementToggles value={engagementMetrics} onChange={setEngagementMetrics} />}>
            <ReactECharts className="dashboard-chart" option={engagementOption(overview.engagement_over_time, engagementMetrics)} />
          </Card>
        </Col>
      </Row>
    </>
  );
}
