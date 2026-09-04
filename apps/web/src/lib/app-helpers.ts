import type {
  ExtractionConfig,
  ExtractionMode,
  PipelineExecutionSummary,
  PipelineStageProgress,
  PipelineStatusMode,
  PlatformName,
  SocialPlatform,
} from "./api";

export type JobSummary = {
  job_id: string;
  service: string;
  status: string;
  assigned_worker?: string | null;
  target_url: string;
  created_at: string;
  updated_at: string | null;
  error: string | null;
  result: {
    title?: string;
    candidate_count?: number;
    extracted_row_count?: number;
  } | null;
  extraction_mode: ExtractionMode;
};

export type PageId =
  | "running-jobs"
  | "content-management"
  | "content-enrichment"
  | "comment-enrichment"
  | "issue-detection"
  | "geo-intelligence"
  | "admin-settings"
  | "user-management"
  | "instagram-auth"
  | "instagram-targets"
  | "instagram-lab";

export type RecentJobRow = PipelineExecutionSummary & {
  source: "pipeline" | "jobs-fallback";
};

export function formatDate(value: string | null) {
  if (!value) {
    return "-";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatDateOnly(value: string | null | undefined) {
  if (!value) {
    return "-";
  }

  const dateOnlyMatch = value.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (dateOnlyMatch) {
    const [, year, month, day] = dateOnlyMatch;
    return new Intl.DateTimeFormat("id-ID", {
      dateStyle: "medium",
      timeZone: "UTC",
    }).format(Date.UTC(Number(year), Number(month) - 1, Number(day)));
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
  }).format(date);
}

export function maskUsername(username: string | null | undefined) {
  const trimmed = username?.trim();
  if (!trimmed) {
    return "-";
  }
  if (/^[^*]{1,3}\*\*\*[^*]{0,2}$/.test(trimmed)) {
    return trimmed;
  }

  if (trimmed.length <= 2) {
    return `${trimmed.slice(0, 1)}***`;
  }
  if (trimmed.length === 3) {
    return `${trimmed.slice(0, 1)}***${trimmed.slice(-1)}`;
  }

  return `${trimmed.slice(0, 3)}***${trimmed.slice(-2)}`;
}

export function platformLabel(platform: PlatformName, platforms: SocialPlatform[]) {
  return platforms.find((item) => item.name === platform)?.display_name || platform;
}

export function pageTitle(page: PageId, platform: PlatformName, platforms: SocialPlatform[]) {
  if (page === "running-jobs") {
    return `${platformLabel(platform, platforms)} Operational Workspace`;
  }
  if (page === "user-management") {
    return "User Management";
  }
  if (page === "content-management") {
    return "Content Management";
  }
  if (page === "content-enrichment") {
    return "Content Enrichment";
  }
  if (page === "comment-enrichment") {
    return "Comment Enrichment";
  }
  if (page === "issue-detection") {
    return "Issue Detection";
  }
  if (page === "geo-intelligence") {
    return "Geo Intelligence";
  }
  if (page === "admin-settings") {
    return "Admin Settings";
  }
  if (page === "instagram-auth") {
    return `${platformLabel(platform, platforms)} Account Session Manager`;
  }
  if (page === "instagram-targets") {
    return `${platformLabel(platform, platforms)} Target Account Registry`;
  }
  return `${platformLabel(platform, platforms)} Direct Scraping Lab`;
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
  return `${config.name} (${formatDate(config.created_at)})`;
}

export function formatPipelineMode(mode: PipelineStatusMode) {
  if (mode === "manual") {
    return "Manual";
  }
  if (mode === "auto_running") {
    return "Auto Running";
  }
  if (mode === "error") {
    return "Error";
  }
  return "Stopped";
}

export function formatDurationFromDates(startedAt: string | null, finishedAt: string | null) {
  if (!startedAt || !finishedAt) {
    return "-";
  }

  const started = new Date(startedAt);
  const finished = new Date(finishedAt);
  if (Number.isNaN(started.getTime()) || Number.isNaN(finished.getTime())) {
    return "-";
  }

  const totalSeconds = Math.max(0, Math.round((finished.getTime() - started.getTime()) / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;

  if (hours > 0) {
    return `${hours}j ${minutes}m`;
  }
  if (minutes > 0) {
    return `${minutes}m ${seconds}d`;
  }
  return `${seconds}d`;
}

export function isPositiveInteger(value: string) {
  return Number.isInteger(Number(value)) && Number(value) > 0;
}

export function isPositiveNumber(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0;
}

export function isValidUrl(value: string) {
  try {
    new URL(value);
    return true;
  } catch {
    return false;
  }
}

export function flattenStageProgress(progress: PipelineStageProgress | null | undefined) {
  if (!progress) {
    return {
      found: null,
      new: null,
      processed: null,
      failed: null,
    };
  }

  const found = progress.job_1?.found ?? null;
  const nextNew = progress.job_1?.new ?? null;
  const processed =
    progress.job_6?.processed ??
    progress.job_5?.processed ??
    progress.job_4?.processed ??
    progress.job_3?.processed ??
    progress.job_2?.processed ??
    null;
  const failed =
    progress.job_6?.failed ??
    progress.job_5?.failed ??
    progress.job_4?.failed ??
    progress.job_3?.failed ??
    progress.job_2?.failed ??
    null;

  return {
    found,
    new: nextNew,
    processed,
    failed,
  };
}

export function fallbackExecutionFromJob(job: JobSummary): RecentJobRow {
  return {
    job_id: job.job_id,
    execution_type: "manual_once",
    job_type: job.extraction_mode,
    target_account: job.target_url,
    assigned_worker: job.assigned_worker ?? null,
    status: job.status,
    started_at: job.created_at,
    finished_at: job.updated_at,
    duration: formatDurationFromDates(job.created_at, job.updated_at),
    error_message: job.error,
    found: job.result?.candidate_count ?? null,
    new: null,
    processed: job.result?.extracted_row_count ?? null,
    failed: job.error ? 1 : 0,
    stage_progress: null,
    source: "jobs-fallback",
  };
}
