import type { AnalyticsPoint, EnrichmentCoverage, TopicTrendSeries } from "@/lib/api/types";

import type { EngagementMetric } from "../constants";
import { formatLabel, formatNumber, formatShortDate } from "../formatters";

export function lineOption(
  points: AnalyticsPoint[],
  key: keyof AnalyticsPoint,
  color: string,
  options?: { xAxisLabels?: string[]; seriesName?: string },
) {
  return {
    grid: { top: 18, right: 14, bottom: 28, left: 42 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: options?.xAxisLabels ?? points.map((point) => formatShortDate(point.date)),
      axisLabel: { color: "#66708b" },
      axisLine: { lineStyle: { color: "#dfe7f6" } },
    },
    yAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "#edf2fb" } },
      axisLabel: { color: "#66708b" },
    },
    series: [
      {
        type: "line",
        name: options?.seriesName,
        smooth: true,
        data: points.map((point) => Number(point[key]) || 0),
        symbolSize: 7,
        lineStyle: { color, width: 3 },
        itemStyle: { color },
        areaStyle: { color: "rgba(37, 99, 235, 0.08)" },
      },
    ],
  };
}

export function topicTrendOption(series: TopicTrendSeries[]) {
  const colors = ["#2563eb", "#7c3aed", "#16a34a", "#f59e0b", "#db2777"];
  const dates = series[0]?.points.map((point) => formatShortDate(point.date)) ?? [];
  return {
    color: colors,
    grid: { top: 34, right: 16, bottom: 28, left: 42 },
    tooltip: { trigger: "axis" },
    legend: { top: 0, textStyle: { color: "#66708b", fontSize: 10 } },
    xAxis: { type: "category", boundaryGap: false, data: dates, axisLabel: { color: "#66708b" } },
    yAxis: { type: "value", splitLine: { lineStyle: { color: "#edf2fb" } }, axisLabel: { color: "#66708b" } },
    series: series.map((item) => ({
      name: formatLabel(item.topic),
      type: "line",
      smooth: true,
      symbolSize: 5,
      data: item.points.map((point) => point.contents),
    })),
  };
}

export function engagementOption(points: AnalyticsPoint[], metrics: EngagementMetric[]) {
  const selectedMetrics: EngagementMetric[] = metrics.length ? metrics : ["likes", "comments", "views"];
  const meta: Record<EngagementMetric, { label: string; color: string }> = {
    likes: { label: "Likes", color: "#2563eb" },
    comments: { label: "Comments", color: "#7c3aed" },
    views: { label: "Views", color: "#16a34a" },
  };
  return {
    color: selectedMetrics.map((metric) => meta[metric].color),
    grid: { top: 18, right: 16, bottom: 28, left: 42 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: points.map((point) => formatShortDate(point.date)),
      axisLabel: { color: "#66708b" },
    },
    yAxis: { type: "value", splitLine: { lineStyle: { color: "#edf2fb" } }, axisLabel: { color: "#66708b" } },
    series: selectedMetrics.map((metric) => ({
      name: meta[metric].label,
      type: "line",
      smooth: true,
      data: points.map((point) => point[metric]),
    })),
  };
}

export function coverageOption(coverage: EnrichmentCoverage) {
  return {
    series: [
      {
        type: "pie",
        radius: ["58%", "78%"],
        label: { show: false },
        data: [
          { name: "Relevant", value: coverage.relevant, itemStyle: { color: "#16b86a" } },
          { name: "Skipped", value: coverage.skipped, itemStyle: { color: "#cbd5e1" } },
          { name: "Pending", value: coverage.pending, itemStyle: { color: "#f59e0b" } },
        ],
      },
    ],
    graphic: [
      {
        type: "text",
        left: "center",
        top: "42%",
        style: {
          text: `${formatNumber(coverage.coverage_rate)}%\nTercakup`,
          textAlign: "center",
          fill: "#111832",
          fontSize: 16,
          fontWeight: 800,
        },
      },
    ],
  };
}
