import type { PlatformName, SocialPlatform, SocialTargetAccount, TargetScope } from "../../../lib/api";
import type { JobSummary } from "../../../lib/app-helpers";

export type HealthState = {
  status: string;
  environment: string;
};

export type ActionKind = "discover-once" | "full-pipeline-once" | "start-auto" | "stop-auto";

export type UsePipelineDashboardOptions = {
  activePlatform: PlatformName;
  activePage: string;
  setActivePlatform: (platform: PlatformName) => void;
};

export type BuildActionPayloadOptions = {
  activePlatform: PlatformName;
  selectedAccountId: string;
  targetScope: TargetScope;
  selectedTargetAccountId: string;
  maxScroll: string;
  stopAfterNoNew: string;
  minDelay: string;
  maxDelay: string;
  initialMaxPosts: string;
  incrementalMaxPosts: string;
  selectedDiscoverConfigId: string;
  selectedCaptionConfigId: string;
  selectedCommentsConfigId: string;
  runCommentStage: boolean;
};

export type ValidateBeforeActionOptions = {
  action: ActionKind;
  activePlatform: PlatformName;
  platforms: SocialPlatform[];
  selectedAccountId: string;
  selectedDiscoverConfigId: string;
  selectedCaptionConfigId: string;
  selectedCommentsConfigId: string;
  runCommentStage: boolean;
  maxScroll: string;
  stopAfterNoNew: string;
  initialMaxPosts: string;
  incrementalMaxPosts: string;
  minDelay: string;
  maxDelay: string;
  targetScope: TargetScope;
  selectedTargetAccountId: string;
};

export type PipelineStats = {
  queued: number;
  running: number;
  succeeded: number;
  failed: number;
};

export type DerivedCrawlMode = {
  hasLastCrawledAtField: boolean;
  specificTargetCrawlMode: string;
};

export const ACTIVE_EXECUTION_STATUSES = new Set(["pending", "queued", "running"]);
export const ACTIVE_AUTO_REFRESH_INTERVAL_MS = 30000;
export const IDLE_AUTO_REFRESH_INTERVAL_MS = 60000;

export const INITIAL_LIMIT_DEFAULTS = {
  max_posts: 300,
} as const;

export const INCREMENTAL_LIMIT_DEFAULTS = {
  max_posts: 30,
} as const;

export const CRAWL_SETTINGS_DEFAULTS = {
  max_scroll: 100,
  stop_after_no_new_items: 5,
  min_delay: 5.0,
  max_delay: 10.0,
} as const;

export type SelectedTargetAccount = SocialTargetAccount | null;
export type VisibleJobs = JobSummary[];
