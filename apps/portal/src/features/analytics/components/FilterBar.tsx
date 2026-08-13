import { Button, Card, Col, Row, Select } from "antd";
import { ReloadOutlined } from "@ant-design/icons";

import type { AnalyticsQuery } from "@/lib/api/analytics";
import type { AnalyticsOptions } from "@/lib/api/types";

import { toSelectOption } from "../formatters";

export function FilterBar({
  onChange,
  onReset,
  options,
  query,
}: {
  onChange: (changes: Partial<AnalyticsQuery>) => void;
  onReset: () => void;
  options?: AnalyticsOptions;
  query: AnalyticsQuery;
}) {
  return (
    <Card className="filter-card" size="small">
      <Row gutter={[12, 12]} align="bottom">
        <Col xs={24} sm={12} md={8} xl={4}>
          <FilterSelect
            label="Date Range"
            value={query.dateRange}
            onChange={(dateRange) => onChange({ dateRange })}
            options={[
              { value: "7", label: "7 Hari Terakhir" },
              { value: "14", label: "14 Hari Terakhir" },
              { value: "30", label: "30 Hari Terakhir" },
            ]}
          />
        </Col>
        <Col xs={24} sm={12} md={8} xl={4}>
          <FilterSelect
            label="Platform"
            value={query.platform}
            onChange={(platform) => onChange({ platform })}
            options={[{ value: "", label: "Semua Platform" }, ...(options?.platforms ?? []).map(toSelectOption)]}
          />
        </Col>
        <Col xs={24} sm={12} md={8} xl={4}>
          <FilterSelect
            label="Topic"
            value={query.topic}
            onChange={(topic) => onChange({ topic })}
            options={[{ value: "", label: "Semua Topik" }, ...(options?.topics ?? []).map(toSelectOption)]}
          />
        </Col>
        <Col xs={24} sm={12} md={8} xl={4}>
          <FilterSelect
            label="Main Entity"
            value={query.entity}
            onChange={(entity) => onChange({ entity })}
            options={[{ value: "", label: "Semua Entity" }, ...(options?.entities ?? []).map(toSelectOption)]}
          />
        </Col>
        <Col xs={24} sm={12} md={8} xl={4}>
          <FilterSelect
            label="Location"
            value={query.location}
            onChange={(location) => onChange({ location })}
            options={[{ value: "", label: "Semua Lokasi" }, ...(options?.locations ?? []).map(toSelectOption)]}
          />
        </Col>
        <Col xs={24} sm={12} md={8} xl={4}>
          <Button block icon={<ReloadOutlined />} onClick={onReset}>
            Reset Filter
          </Button>
        </Col>
      </Row>
    </Card>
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
      <Select value={value} options={options} onChange={onChange} popupMatchSelectWidth={false} />
    </label>
  );
}

