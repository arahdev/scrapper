import { Card, Empty } from "antd";

import type { AnalyticsOverview } from "@/lib/api/types";

import { BarList } from "./BarList";
import { SourceTable } from "./SourceTable";

export function DimensionPage({ activePath, overview }: { activePath: string; overview: AnalyticsOverview }) {
  if (activePath.endsWith("/topics")) {
    return (
      <Card title="Topics" className="page-card">
        <BarList items={overview.topic_distribution} valueKey="value" />
      </Card>
    );
  }
  if (activePath.endsWith("/entities")) {
    return (
      <Card title="Entities" className="page-card">
        <BarList items={overview.top_entities} valueKey="value" />
      </Card>
    );
  }
  if (activePath.endsWith("/locations")) {
    return (
      <Card title="Locations" className="page-card">
        <BarList items={overview.top_locations} valueKey="value" />
      </Card>
    );
  }
  if (activePath.endsWith("/sources")) {
    return (
      <Card title="Sources" className="page-card">
        <SourceTable items={overview.top_sources} />
      </Card>
    );
  }
  return (
    <Card title="Reports" className="page-card">
      <Empty description="Belum ada laporan terjadwal untuk filter ini." />
    </Card>
  );
}

