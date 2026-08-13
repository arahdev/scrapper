import { Flex } from "antd";
import ReactECharts from "echarts-for-react";

import type { EnrichmentCoverage } from "@/lib/api/types";

import { coverageOption } from "../charts/options";
import { formatNumber } from "../formatters";

export function CoverageCard({ coverage }: { coverage: EnrichmentCoverage }) {
  return (
    <Flex className="coverage-box" gap={18} align="center" wrap>
      <ReactECharts className="coverage-chart" option={coverageOption(coverage)} />
      <div className="coverage-list">
        <span>
          <i className="green" />
          Relevant <b>{formatNumber(coverage.relevant)}</b>
        </span>
        <span>
          <i />
          Skipped / Tidak Relevan <b>{formatNumber(coverage.skipped)}</b>
        </span>
        <span>
          <i className="orange" />
          Pending <b>{formatNumber(coverage.pending)}</b>
        </span>
      </div>
    </Flex>
  );
}

