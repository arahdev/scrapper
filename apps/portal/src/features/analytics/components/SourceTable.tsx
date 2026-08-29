import { Table } from "antd";
import type { TablePaginationConfig } from "antd/es/table";

import type { SourceAccountItem } from "@/lib/api/types";

import { formatNumber, formatPercent } from "../formatters";

export function SourceTable({
  items,
  loading = false,
  onPageChange,
  page,
  pageSize,
  total,
}: {
  items: SourceAccountItem[];
  loading?: boolean;
  onPageChange?: (page: number, pageSize: number) => void;
  page?: number;
  pageSize?: number;
  total?: number;
}) {
  const pagination: false | TablePaginationConfig =
    total && page && pageSize
      ? {
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          pageSizeOptions: [10, 20, 50, 100],
          showTotal: (itemTotal, range) => `${formatNumber(range[0])}-${formatNumber(range[1])} dari ${formatNumber(itemTotal)}`,
        }
      : false;

  return (
    <Table
      rowKey={(item) => `${item.platform || "unknown"}:${item.account}`}
      className="detail-table"
      loading={loading}
      size={pagination ? "middle" : "small"}
      pagination={pagination}
      scroll={{ x: 620 }}
      onChange={(nextPagination) => onPageChange?.(nextPagination.current ?? 1, nextPagination.pageSize ?? pageSize ?? 20)}
      dataSource={items}
      columns={[
        { title: "Account", dataIndex: "account" },
        { title: "Platform", dataIndex: "platform", render: (value) => value || "-" },
        { title: "Content", dataIndex: "content", render: formatNumber },
        { title: "Relevant", dataIndex: "relevant", render: formatNumber },
        { title: "Rate", dataIndex: "relevance_rate", render: formatPercent },
        { title: "Engagement", dataIndex: "engagement", render: formatNumber },
      ]}
    />
  );
}
