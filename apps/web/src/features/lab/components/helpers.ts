import type {
  ExtractionConfig,
  ExtractionFieldOption,
  ExtractionMode,
  PlatformName,
} from "../../../lib/api";
import type { PreviewPayload } from "./types";

export const EXTRACTION_FIELD_GROUPS: Array<{
  table: ExtractionFieldOption["table"];
  title: string;
}> = [
  { table: "social_contents", title: "Social Contents" },
  { table: "social_comments", title: "Social Comments" },
  { table: "social_target_accounts", title: "Target Accounts" },
];

const TARGET_ACCOUNT_VISIBLE_COLUMNS = new Set([
  "profile_picture_url",
  "post_count",
  "follower_count",
  "following_count",
  "profile_description",
]);

export function buildExtractionFieldGroupOptions(options: ExtractionFieldOption[]) {
  return EXTRACTION_FIELD_GROUPS.map((group) => ({
    label: group.title,
    options: options
      .filter((item) => {
        if (item.table !== group.table) {
          return false;
        }
        if (group.table !== "social_target_accounts") {
          return true;
        }
        return TARGET_ACCOUNT_VISIBLE_COLUMNS.has(item.column);
      })
      .map((item) => ({
        label: item.label === item.column ? item.label : `${item.label} (${item.column})`,
        value: item.column,
      })),
  })).filter((group) => group.options.length > 0);
}

export function platformDisplayLabel(platform: PlatformName) {
  if (platform === "twitter") {
    return "Twitter / X";
  }
  if (platform === "threads") {
    return "Threads";
  }
  return "Instagram";
}

export function normalizeFieldKey(value: string) {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

export function resolveFieldOptionValue(
  options: ExtractionFieldOption[],
  sourcePath: string,
  fallbackLabel: string,
) {
  const normalizedCandidates = [fallbackLabel, sourcePath]
    .map(normalizeFieldKey)
    .filter(Boolean);
  for (const candidate of normalizedCandidates) {
    const option = options.find((item) => item.column === candidate);
    if (option) {
      return option.column;
    }
  }
  return "";
}

export function usesTargetAccount(mode: ExtractionMode) {
  return mode === "post" || mode === "profile";
}

export function formatConfigTimestamp(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function extractionConfigOptionLabel(
  config: ExtractionConfig,
  configs: ExtractionConfig[],
) {
  const duplicateCount = configs.filter(
    (item) =>
      item.extraction_mode === config.extraction_mode &&
      item.name.trim().toLowerCase() === config.name.trim().toLowerCase(),
  ).length;
  if (duplicateCount <= 1) {
    return config.name;
  }
  return `${config.name} (${formatConfigTimestamp(config.created_at)})`;
}

export function renderSummary(data: PreviewPayload | null) {
  if (!data || !data.active_candidate) {
    return data?.message || "Belum ada kandidat aktif.";
  }

  const candidate = data.active_candidate;
  const lines = [
    `Kandidat ${(data.active_index ?? 0) + 1}/${data.candidate_count ?? 0}`,
    `Rows terdeteksi: ${candidate.row_count ?? 0}`,
    `Rows ekstraksi: ${data.extracted_row_count ?? 0}`,
    `Area: ${candidate.area ?? 0}`,
    `Score: ${candidate.score ?? 0}`,
    `Selector: ${candidate.selector || "-"}`,
  ];

  const samples = candidate.sample_texts ?? [];
  if (samples.length) {
    lines.push("", "Sample:");
    samples.forEach((sample, index) => {
      lines.push(`${index + 1}. ${sample}`);
    });
  }

  const scroll = data.scroll ?? null;
  if (scroll) {
    lines.push("");
    lines.push(`Scroll target: ${String(scroll.target || "-")}`);
    lines.push(`Pakai last row: ${scroll.used_last_row ? "ya" : "tidak"}`);
    lines.push(`Attempt: ${String(scroll.attempts || 0)}`);
    lines.push(
      `Rows before/after: ${String(scroll.row_count_before || 0)}/${String(scroll.row_count_after || 0)}`,
    );
    lines.push(`Wait growth: ${scroll.waited_for_growth ? "ya" : "tidak"}`);
    lines.push(`Moved: ${scroll.moved ? "ya" : "tidak"}`);
    lines.push(`Reached end: ${scroll.reached_end ? "ya" : "tidak"}`);
  }

  return lines.join("\n");
}
