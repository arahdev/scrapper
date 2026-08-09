import { Card, Flex, Statistic, Typography } from "antd";
import { HomeOutlined, NumberOutlined, ReloadOutlined, SafetyOutlined, UsergroupAddOutlined } from "@ant-design/icons";
import type { ReactNode } from "react";

import type { AnalyticsKpi } from "@/lib/api/types";

import { formatNumber } from "../formatters";

export function KpiCard({ kpi }: { kpi: AnalyticsKpi }) {
  const delta = kpi.delta_points ?? kpi.delta_percent ?? 0;
  const positive = delta >= 0;
  return (
    <Card className="kpi-card">
      <Flex gap={14} align="center">
        <span className={`kpi-icon ${kpi.key}`}>{kpiIcon(kpi.key)}</span>
        <Statistic
          title={kpi.label}
          value={kpi.value}
          precision={kpi.key === "relevance_rate" ? 1 : 0}
          suffix={kpi.key === "relevance_rate" ? "%" : undefined}
        />
      </Flex>
      <Typography.Text className={positive ? "kpi-delta" : "kpi-delta down"}>
        {positive ? "+" : ""}
        {formatNumber(delta)}
        {kpi.delta_points == null ? "%" : " pp"} vs 7 hari sebelumnya
      </Typography.Text>
    </Card>
  );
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

