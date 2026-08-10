import { Progress, Table, Typography } from "antd";
import type { ColumnsType, TablePaginationConfig } from "antd/es/table";

import type { BreakdownItem } from "@/lib/api/types";

import { formatLabel, formatNumber, formatPercent } from "../formatters";

export function BreakdownTable({
  items,
  loading,
  onPageChange,
  page,
  pageSize,
  total,
}: {
  items: BreakdownItem[];
  loading: boolean;
  onPageChange: (page: number, pageSize: number) => void;
  page: number;
  pageSize: number;
  total: number;
}) {
  const maxValue = Math.max(...items.map((item) => item.value), 1);
  const columns: ColumnsType<BreakdownItem> = [
    {
      title: "Nama",
      dataIndex: "label",
      fixed: "left",
      width: 220,
      render: (label: string) => (
        <Typography.Text strong ellipsis>
          {formatLabel(label)}
        </Typography.Text>
      ),
    },
    {
      title: "Content",
      dataIndex: "value",
      width: 220,
      render: (value: number) => (
        <div className="table-progress-cell">
          <Progress percent={(value / maxValue) * 100} showInfo={false} size="small" />
          <strong>{formatNumber(value)}</strong>
        </div>
      ),
      sorter: (a, b) => a.value - b.value,
    },
    {
      title: "Distribusi",
      dataIndex: "percent",
      width: 110,
      render: formatPercent,
      sorter: (a, b) => a.percent - b.percent,
    },
    {
      title: "Relevant",
      dataIndex: "relevant",
      width: 120,
      render: (value: number | undefined) => formatNumber(value ?? 0),
      sorter: (a, b) => (a.relevant ?? 0) - (b.relevant ?? 0),
    },
    {
      title: "Rate",
      dataIndex: "relevance_rate",
      width: 100,
      render: (value: number | undefined) => formatPercent(value ?? 0),
      sorter: (a, b) => (a.relevance_rate ?? 0) - (b.relevance_rate ?? 0),
    },
    {
      title: "Comments",
      dataIndex: "comments",
      width: 120,
      render: (value: number | undefined) => formatNumber(value ?? 0),
      sorter: (a, b) => (a.comments ?? 0) - (b.comments ?? 0),
    },
    {
      title: "Engagement",
      dataIndex: "engagement",
      width: 140,
      render: (value: number | undefined) => formatNumber(value ?? 0),
      sorter: (a, b) => (a.engagement ?? 0) - (b.engagement ?? 0),
    },
  ];

  const pagination: TablePaginationConfig = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    pageSizeOptions: [10, 20, 50, 100],
    showTotal: (itemTotal, range) => `${formatNumber(range[0])}-${formatNumber(range[1])} dari ${formatNumber(itemTotal)}`,
  };

  return (
    <Table
      rowKey="label"
      className="detail-table"
      columns={columns}
      dataSource={items}
      loading={loading}
      pagination={pagination}
      scroll={{ x: 980 }}
      size="middle"
      onChange={(nextPagination) => onPageChange(nextPagination.current ?? 1, nextPagination.pageSize ?? pageSize)}
    />
  );
}
