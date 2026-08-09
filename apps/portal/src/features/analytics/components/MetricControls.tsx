import { Checkbox, Segmented } from "antd";

import {
  engagementMetricOptions,
  type EngagementMetric,
  volumeMetricOptions,
  type VolumeMetric,
} from "../constants";

export function VolumeSegmented({ onChange, value }: { onChange: (value: VolumeMetric) => void; value: VolumeMetric }) {
  return (
    <Segmented
      className="chart-segmented"
      size="small"
      options={[...volumeMetricOptions]}
      value={value}
      onChange={(nextValue) => onChange(nextValue as VolumeMetric)}
    />
  );
}

export function EngagementToggles({
  onChange,
  value,
}: {
  onChange: (value: EngagementMetric[]) => void;
  value: EngagementMetric[];
}) {
  return (
    <Checkbox.Group
      className="chart-checks"
      options={[...engagementMetricOptions]}
      value={value}
      onChange={(nextValue) => onChange(nextValue as EngagementMetric[])}
    />
  );
}
