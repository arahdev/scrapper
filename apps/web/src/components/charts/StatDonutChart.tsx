import ReactECharts from "echarts-for-react";

type StatDonutChartDatum = {
  label: string;
  value: number;
  color: string;
};

type StatDonutChartProps = {
  data: StatDonutChartDatum[];
  height?: number;
};

export default function StatDonutChart({
  data,
  height = 280,
}: StatDonutChartProps) {
  return (
    <ReactECharts
      style={{ height }}
      option={{
        backgroundColor: "transparent",
        tooltip: {
          trigger: "item",
        },
        legend: {
          bottom: 0,
          icon: "circle",
          textStyle: {
            color: "#617063",
          },
        },
        series: [
          {
            type: "pie",
            radius: ["55%", "78%"],
            center: ["50%", "42%"],
            avoidLabelOverlap: true,
            itemStyle: {
              borderColor: "#f8fbf6",
              borderWidth: 4,
            },
            label: {
              show: true,
              formatter: "{b}\n{c}",
              color: "#172019",
              fontWeight: 600,
            },
            data: data.map((item) => ({
              name: item.label,
              value: item.value,
              itemStyle: {
                color: item.color,
              },
            })),
          },
        ],
      }}
    />
  );
}
