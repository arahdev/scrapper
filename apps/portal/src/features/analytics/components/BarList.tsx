import { Empty, Flex, List, Progress, Typography } from "antd";

import type { BreakdownItem } from "@/lib/api/types";

import { formatLabel, formatNumber } from "../formatters";

export function BarList({ items, valueKey = "percent" }: { items: BreakdownItem[]; valueKey?: "percent" | "value" }) {
  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Tidak ada data untuk filter ini." />;
  }
  const maxValue = Math.max(...items.map((item) => item[valueKey]), 1);
  return (
    <List
      className="analytics-list"
      dataSource={items}
      renderItem={(item, index) => (
        <List.Item>
          <Flex className="progress-item" gap={12} align="center">
            <Typography.Text ellipsis className="progress-label">
              {formatLabel(item.label)}
            </Typography.Text>
            <Progress
              percent={Math.max(4, (item[valueKey] / maxValue) * 100)}
              showInfo={false}
              size="small"
              strokeColor={["#2563eb", "#3b82f6", "#6366f1", "#7c3aed", "#a855f7"][index % 5]}
            />
            <Typography.Text className="progress-value">
              {valueKey === "percent" ? `${formatNumber(item.percent)}%` : formatNumber(item.value)}
            </Typography.Text>
          </Flex>
        </List.Item>
      )}
    />
  );
}
