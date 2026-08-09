import { Table } from "antd";

import type { SourceAccountItem } from "@/lib/api/types";

import { formatNumber } from "../formatters";

export function SourceTable({ items }: { items: SourceAccountItem[] }) {
  return (
    <Table
      rowKey="account"
      size="small"
      pagination={false}
      scroll={{ x: 620 }}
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

