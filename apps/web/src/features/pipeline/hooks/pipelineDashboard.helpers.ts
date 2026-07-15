import type { PipelineActionPayload } from "../../../lib/api";
import { isPositiveInteger, isPositiveNumber, platformLabel, type JobSummary } from "../../../lib/app-helpers";
import type {
  BuildActionPayloadOptions,
  DerivedCrawlMode,
  PipelineStats,
  SelectedTargetAccount,
  ValidateBeforeActionOptions,
} from "./pipelineDashboard.types";

export function buildActionPayload({
  activePlatform,
  selectedAccountId,
  selectedTargetAccountIds,
  maxScroll,
  stopAfterNoNew,
  minDelay,
  maxDelay,
  initialMaxPosts,
  incrementalMaxPosts,
  selectedDiscoverConfigId,
  selectedCaptionConfigId,
  selectedCommentsConfigId,
  runCommentStage,
}: BuildActionPayloadOptions): PipelineActionPayload {
  return {
    platform: activePlatform,
    account_id: selectedAccountId,
    target_account_ids: selectedTargetAccountIds.map((item) => Number(item)),
    crawl_settings: {
      max_scroll: Number(maxScroll),
      stop_after_no_new_items: Number(stopAfterNoNew),
      min_delay: Number(minDelay),
      max_delay: Number(maxDelay),
    },
    initial_limits: {
      max_posts: Number(initialMaxPosts),
    },
    incremental_limits: {
      max_posts: Number(incrementalMaxPosts),
    },
    stage_configs: {
      discover_config_id: selectedDiscoverConfigId,
      caption_config_id: selectedCaptionConfigId || null,
      comments_config_id: runCommentStage ? selectedCommentsConfigId || null : null,
      comments_enabled: runCommentStage,
    },
  };
}

export function validateBeforeAction({
  action,
  activePlatform,
  platforms,
  selectedAccountId,
  selectedDiscoverConfigId,
  selectedCaptionConfigId,
  selectedCommentsConfigId,
  runCommentStage,
  maxScroll,
  stopAfterNoNew,
  initialMaxPosts,
  incrementalMaxPosts,
  minDelay,
  maxDelay,
  selectedTargetAccountIds,
}: ValidateBeforeActionOptions) {
  if (!selectedAccountId) {
    throw new Error(
      `Pilih account ${platformLabel(activePlatform, platforms)} sebelum menjalankan action.`,
    );
  }
  if (!selectedDiscoverConfigId) {
    throw new Error("Config Job 1 wajib dipilih.");
  }

  const requiresFullPipelineConfig =
    action === "full-pipeline-once" || action === "start-auto";
  if (requiresFullPipelineConfig && !selectedCaptionConfigId) {
    throw new Error("Config Job 2 wajib dipilih untuk full pipeline.");
  }
  if (requiresFullPipelineConfig && runCommentStage && !selectedCommentsConfigId) {
    throw new Error("Config Job 3 wajib dipilih saat comments aktif.");
  }

  const integerInputs = [
    { label: "max_scroll", value: maxScroll },
    { label: "stop_after_no_new_items", value: stopAfterNoNew },
    { label: "Initial max_posts", value: initialMaxPosts },
    { label: "Incremental max_posts", value: incrementalMaxPosts },
  ];
  const invalidInput = integerInputs.find((item) => !isPositiveInteger(item.value));
  if (invalidInput) {
    throw new Error(`${invalidInput.label} harus angka lebih dari 0.`);
  }

  const delayInputs = [
    { label: "jeda min", value: minDelay },
    { label: "jeda max", value: maxDelay },
  ];
  const invalidDelayInput = delayInputs.find((item) => !isPositiveNumber(item.value));
  if (invalidDelayInput) {
    throw new Error(`${invalidDelayInput.label} harus angka lebih dari 0.`);
  }
  if (Number(maxDelay) < Number(minDelay)) {
    throw new Error("jeda max harus lebih besar atau sama dengan jeda min.");
  }

  if (!selectedTargetAccountIds.length) {
    throw new Error("Pilih minimal satu registered target account.");
  }
}

export function derivePipelineStats(visibleJobs: JobSummary[]): PipelineStats {
  const queued = visibleJobs.filter((job) => job.status === "queued").length;
  const running = visibleJobs.filter((job) => job.status === "running").length;
  const succeeded = visibleJobs.filter((job) => job.status === "succeeded").length;
  const failed = visibleJobs.filter((job) => job.status === "failed").length;

  return { queued, running, succeeded, failed };
}

export function deriveCrawlMode(selectedTargetAccount: SelectedTargetAccount): DerivedCrawlMode {
  if (!selectedTargetAccount.length) {
    return {
      hasLastCrawledAtField: false,
      specificTargetCrawlMode: "Unknown",
    };
  }

  const hasLastCrawledAtField = selectedTargetAccount.every((target) =>
    Object.prototype.hasOwnProperty.call(target, "last_crawled_at"),
  );
  const crawlModes = new Set(
    selectedTargetAccount.map((target) =>
      !hasLastCrawledAtField
        ? "Unknown"
        : target.last_crawled_at
          ? "Incremental Crawl"
          : "Initial Crawl",
    ),
  );
  const specificTargetCrawlMode = crawlModes.size === 1 ? [...crawlModes][0] : "Mixed";

  return {
    hasLastCrawledAtField,
    specificTargetCrawlMode,
  };
}
