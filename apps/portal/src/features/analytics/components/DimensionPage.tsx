import { useEffect, useMemo, useState } from "react";
import { Alert, Card, Empty, Space, Tag } from "antd";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { AnalyticsBreakdownResponse, AnalyticsOverview, AnalyticsSourcesResponse } from "@/lib/api/types";

import { useDimensionData, type DimensionKind } from "../hooks/useDimensionData";
import { formatNumber } from "../formatters";
import { BreakdownTable } from "./BreakdownTable";
import { ReportsPage } from "./ReportsPage";
import { SourceTable } from "./SourceTable";

const dimensionConfig: Record<string, { kind: DimensionKind; title: string; description: string }> = {
  "/analytics/topics": {
    kind: "topics",
    title: "Topics",
    description: "Distribusi seluruh topik dalam filter aktif.",
  },
  "/analytics/entities": {
    kind: "entities",
    title: "Entities",
    description: "Entity utama lengkap beserta kontribusi dan engagement.",
  },
  "/analytics/locations": {
    kind: "locations",
    title: "Locations",
    description: "Sebaran lokasi lengkap dari konten yang masuk.",
  },
  "/analytics/sources": {
    kind: "sources",
    title: "Sources",
    description: "Akun sumber lengkap beserta relevansi dan engagement.",
  },
};

export function DimensionPage({
  activePath,
  overview,
  query,
}: {
  activePath: string;
  overview: AnalyticsOverview;
  query: AnalyticsQuery;
}) {
  const config = dimensionConfig[activePath] ?? null;
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const { data, error, loading } = useDimensionData({ kind: config?.kind ?? null, page, pageSize, query });

  useEffect(() => {
    setPage(1);
  }, [activePath, query.dateRange, query.entity, query.location, query.platform, query.search, query.topic]);

  const total = data?.total ?? 0;
  const cardExtra = useMemo(
    () =>
      config ? (
        <Space>
          <Tag color="blue">{formatNumber(total)} item</Tag>
          <Tag>Page {formatNumber(page)}</Tag>
        </Space>
      ) : null,
    [config, page, total],
  );

  if (activePath.endsWith("/reports")) {
    return <ReportsPage overview={overview} />;
  }

  if (!config) {
    return (
      <Card className="page-card">
        <Empty description="Halaman analytics tidak ditemukan." />
      </Card>
    );
  }

  return (
    <Card className="page-card dimension-card" title={config.title} extra={cardExtra}>
      <p className="dimension-description">{config.description}</p>
      {error ? <Alert className="dimension-alert" type="warning" showIcon message={error} /> : null}
      {config.kind === "sources" ? (
        <SourceTable
          items={((data as AnalyticsSourcesResponse | null)?.items ?? [])}
          loading={loading}
          page={page}
          pageSize={pageSize}
          total={total}
          onPageChange={(nextPage, nextPageSize) => {
            setPage(nextPage);
            setPageSize(nextPageSize);
          }}
        />
      ) : (
        <BreakdownTable
          items={((data as AnalyticsBreakdownResponse | null)?.items ?? [])}
          loading={loading}
          page={page}
          pageSize={pageSize}
          total={total}
          onPageChange={(nextPage, nextPageSize) => {
            setPage(nextPage);
            setPageSize(nextPageSize);
          }}
        />
      )}
    </Card>
  );
}
