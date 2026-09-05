export type ExtractionMode =
  | "post"
  | "caption"
  | "comment"
  | "profile";

export type PlatformName = string;
export type SocialTargetAccountType =
  | "MEDIA"
  | "GOVERNMENT"
  | "POLITICIAN"
  | "PUBLIC_FIGURE"
  | "BRAND"
  | "COMPANY"
  | "ORGANIZATION"
  | "COMMUNITY"
  | "ACADEMIC"
  | "INFLUENCER"
  | "NGO";
export type SocialTargetCommentsCrawlMode = "ALL" | "MIN_COMMENT_COUNT";
export type SocialContentMaturityStatus = "UNKNOWN" | "IMMATURE" | "MATURE";

export type AuthUser = {
  id: string;
  email: string;
  display_name: string | null;
  role: string;
  is_active: boolean;
  totp_enabled?: boolean;
  totp_verified_at?: string | null;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
};

export type AuthTokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_at: string;
  refresh_expires_at: string;
  user: AuthUser;
};

export type AuthTwoFactorRequiredResponse = {
  two_factor_required: true;
  challenge: "setup" | "verify";
  two_factor_token: string;
  expires_at: string;
  user: AuthUser;
};

export type AuthLoginResponse = AuthTokenResponse | AuthTwoFactorRequiredResponse;

export type AuthTotpSetupResponse = {
  qr_code_data_url: string;
  issuer: string;
  account_name: string;
};

export type UserListResponse = {
  items: AuthUser[];
};

export type SocialPlatform = {
  name: string;
  display_name: string;
  platform_code: string;
  base_url: string;
  worker_url: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type SocialAccountStatus =
  | "SESSION_NOT_FOUND"
  | "NEED_RELOGIN"
  | "CHALLENGE_REQUIRED"
  | "NETWORK_TIMEOUT"
  | "UNKNOWN_ERROR"
  | "VALID"
  | "LOGIN_PENDING"
  | "LOGIN_SESSION_SAVED"
  | "CANCELLED"
  | "LOGGED_OUT"
  | "IDLE";

export type SocialAccount = {
  id: string;
  platform: PlatformName;
  account_key: string;
  label: string;
  username: string | null;
  storage_state_path: string;
  session_status: SocialAccountStatus;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SocialAccountSessionImportPayload = {
  sessionid?: string | null;
  cookie_header?: string | null;
  cookies?: Record<string, string> | null;
};

export type SocialTargetAccount = {
  id: number;
  platform: PlatformName;
  label: string;
  username: string;
  account_type?: SocialTargetAccountType | null;
  geo_context?: SocialTargetGeoContext | null;
  target_url: string;
  is_active?: boolean;
  comments_enabled?: boolean;
  comments_crawl_mode?: SocialTargetCommentsCrawlMode;
  comments_min_count?: number | null;
  last_crawled_at?: string | null;
  profile_picture_url?: string | null;
  post_count?: number | null;
  follower_count?: number | null;
  following_count?: number | null;
  profile_description?: string | null;
  created_at: string;
  updated_at: string;
};

export type SocialTargetGeoContext = {
  city?: string | null;
  regency?: string | null;
  province?: string | null;
  country?: string | null;
};

export type GeoRegionLevel = "province" | "regency" | "district" | "village";
export type GeoMapResolution =
  | "POI"
  | "STREET"
  | "VILLAGE"
  | "DISTRICT"
  | "REGENCY_CITY"
  | "PROVINCE"
  | "COUNTRY";
export type GeoCoordinateAccuracy = "EXACT" | "REPRESENTATIVE" | "APPROXIMATE";
export type GeoMapStatus = "MATCHED" | "PARTIAL_MATCH";
export type GeoRegionalStatus = "MATCHED" | "PARTIAL_MATCH" | "AMBIGUOUS";

export type GeoIntelligenceQuery = {
  start_date?: string | null;
  end_date?: string | null;
  platform?: PlatformName | null;
  primary_topic?: string | null;
  subtopic?: string | null;
  issue_id?: number | null;
};

export type GeoIntelligenceFilters = {
  start_date: string | null;
  end_date: string | null;
  platform: PlatformName | null;
  primary_topic: string | null;
  subtopic: string | null;
  issue_id: number | null;
};

export type GeoRegionItem = {
  region_code: string;
  region_name: string;
  parent_code: string | null;
  content_count: number;
  issue_count: number;
  matched_count: number;
  partial_match_count: number;
  ambiguous_count: number;
  latitude: number | null;
  longitude: number | null;
  boundary_geojson: string | null;
};

export type GeoIntelligenceSummary = {
  filters: GeoIntelligenceFilters;
  total_geocoded_content: number;
  matched: number;
  partial_match: number;
  ambiguous: number;
  region_count: number;
  issue_count: number;
  top_province: GeoRegionItem | null;
  top_regency: GeoRegionItem | null;
};

export type GeoRegionsResponse = {
  filters: GeoIntelligenceFilters;
  level: GeoRegionLevel;
  items: GeoRegionItem[];
};

export type GeoPointItem = {
  social_content_id: number;
  canonical_name: string | null;
  latitude: number;
  longitude: number;
  map_resolution: GeoMapResolution | null;
  coordinate_accuracy: GeoCoordinateAccuracy | null;
  status: GeoMapStatus;
  province: string | null;
  regency: string | null;
  primary_topic: string | null;
  subtopic: string | null;
};

export type GeoPointsResponse = {
  filters: GeoIntelligenceFilters;
  items: GeoPointItem[];
  limit: number;
};

export type GeoContentItem = {
  id: number;
  platform: PlatformName;
  author_username: string | null;
  caption: string | null;
  published_at: string | null;
  content_url: string;
  content_type: string | null;
  media_type: string | null;
  media_url: string | null;
  like_count: number | null;
  comment_count: number | null;
  share_count: number | null;
  view_count: number | null;
  repost_count: number | null;
  primary_topic: string | null;
  subtopic: string | null;
  main_entity: string | null;
  main_event: string | null;
  event_date: string | null;
  enrichment_status: SocialContentEnrichmentStatus;
  issue_id: number | null;
  issue_name: string | null;
  issue_scope: string | null;
  issue_status: string | null;
  issue_assignment_status: string | null;
  geo_status: GeoRegionalStatus;
};

export type GeoContentsResponse = {
  filters: GeoIntelligenceFilters;
  level: GeoRegionLevel;
  region_code: string;
  items: GeoContentItem[];
  total: number;
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
};

export type WorkerSessionStatus = {
  worker_name?: string | null;
  has_browser: boolean;
  has_context: boolean;
  has_page: boolean;
  url: string;
  title: string;
  candidate_count: number;
  active_index: number;
  next_button_selector: string;
  session_state_available: boolean;
  extraction_mode: ExtractionMode;
  has_extraction_profile: boolean;
  storage_state_path: string;
  headless: boolean;
  worker_busy: boolean;
  worker_queued_tasks: number;
  worker_current_action: string | null;
  worker_action_started_at: string | null;
  worker_last_completed_at: string | null;
  worker_last_error: string | null;
  worker_queue_depth: number;
};

export type WorkerPoolSessionStatus = {
  worker_url: string;
  worker_name?: string | null;
  available: boolean;
  error?: string | null;
  has_browser?: boolean | null;
  has_context?: boolean | null;
  has_page?: boolean | null;
  url?: string | null;
  title?: string | null;
  candidate_count?: number | null;
  active_index?: number | null;
  next_button_selector?: string | null;
  session_state_available?: boolean | null;
  extraction_mode?: ExtractionMode | string | null;
  has_extraction_profile?: boolean | null;
  storage_state_path?: string | null;
  headless?: boolean | null;
  worker_busy?: boolean | null;
  worker_queued_tasks?: number | null;
  worker_current_action?: string | null;
  worker_action_started_at?: string | null;
  worker_last_completed_at?: string | null;
  worker_last_error?: string | null;
  worker_queue_depth?: number | null;
};

export type PipelineCrawlSettings = {
  max_scroll: number;
  stop_after_no_new_items: number;
  min_delay: number;
  max_delay: number;
};

export type PipelineLimits = {
  max_posts: number;
};

export type PipelineStageConfigs = {
  discover_config_id: string;
  caption_config_id?: string | null;
  comments_config_id?: string | null;
  comments_enabled: boolean;
};

export type AdminSettings = {
  content_mature_hours: number;
};

export type ContentMaturitySettingsUpdatePayload = {
  content_mature_hours: number;
};

export type PipelineActionPayload = {
  platform: PlatformName;
  account_id: string;
  target_account_ids: number[];
  crawl_settings: PipelineCrawlSettings;
  initial_limits: PipelineLimits;
  incremental_limits: PipelineLimits;
  stage_configs: PipelineStageConfigs;
};

export type PipelineDispatchResponse = {
  items: PipelineExecutionSummary[];
  total_targets: number;
  skipped_target_ids: number[];
  skipped_targets: string[];
};

export type PipelineStatusMode = "manual" | "auto_running" | "stopped" | "error";
export type PipelineScheduleMode = "interval" | "fixed_time";

export type PipelineScheduleUpdatePayload = {
  schedule_mode: PipelineScheduleMode;
  schedule_interval_hours?: number | null;
  schedule_fixed_times: string[];
};

export type PipelineStatus = {
  mode: PipelineStatusMode;
  started_at: string | null;
  last_scheduled_run_at: string | null;
  next_scheduled_run_at: string | null;
  interval_label: string | null;
  schedule_mode?: PipelineScheduleMode;
  schedule_interval_hours?: number;
  schedule_fixed_times?: string[];
  schedule_timezone?: string | null;
  message?: string | null;
};

export type PipelineStageProgress = {
  job_1?: {
    found?: number | null;
    new?: number | null;
    existing?: number | null;
    duration?: string | null;
  } | null;
  job_2?: {
    processed?: number | null;
    succeeded?: number | null;
    failed?: number | null;
    duration?: string | null;
  } | null;
  job_3?: {
    processed?: number | null;
    collected_comments?: number | null;
    failed?: number | null;
    duration?: string | null;
    last_stop_reason?: string | null;
    last_performed_scrolls?: number | null;
    last_max_scroll?: number | null;
    last_target_comment_count?: number | null;
  } | null;
  job_4?: {
    candidates_found?: number | null;
    processable_candidates?: number | null;
    deferred_candidates?: number | null;
    batch_size?: number | null;
    total_batches?: number | null;
    batches_completed?: number | null;
    processed?: number | null;
    enriched?: number | null;
    skipped?: number | null;
    failed?: number | null;
  } | null;
  job_5?: {
    batch_size?: number | null;
    processed?: number | null;
    assigned?: number | null;
    pending?: number | null;
    low_confidence?: number | null;
    clusters?: number | null;
    issues_created?: number | null;
    issues_updated?: number | null;
    rejected_clusters?: number | null;
    failed?: number | null;
  } | null;
  job_6?: {
    selected?: number | null;
    processed?: number | null;
    failed?: number | null;
    pending?: number | null;
    progress_percentage?: number | null;
    current_step?: string | null;
    run_mode?: string | null;
  } | null;
  job_7?: {
    processed_issues?: number | null;
    skipped?: number | null;
    failed?: number | null;
    metrics_calculated_at?: string | null;
  } | null;
};

export type PipelineExecutionSummary = {
  job_id: string;
  cycle_id?: string | null;
  execution_type: "manual_once" | "scheduled";
  job_type: string;
  target_account: string | null;
  assigned_worker?: string | null;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  duration: string | null;
  error_message: string | null;
  stage_progress?: PipelineStageProgress | null;
  found?: number | null;
  new?: number | null;
  processed?: number | null;
  failed?: number | null;
};

export type PipelineCycleSummary = {
  cycle_id: string;
  execution_type: "manual_once" | "scheduled";
  status: string;
  started_at: string | null;
  finished_at: string | null;
  duration: string | null;
  target_runs: number;
  global_jobs: number;
  total_executions: number;
  found: number;
  new: number;
  processed: number;
  failed: number;
};

export type ContentEnrichmentSummary = {
  eligible_content_count: number;
  pending_count: number;
  processing_count: number;
  done_count: number;
  skipped_count: number;
  failed_count: number;
};

export type ContentEnrichmentItem = {
  social_content_id: number;
  enrichment_status: "PENDING" | "PROCESSING" | "DONE" | "FAILED" | "SKIPPED";
  should_enrich?: boolean | null;
  skip_reason?: string | null;
  primary_topic?: string | null;
  subtopic?: string | null;
  main_entity?: string | null;
  main_event?: string | null;
  location?: string | null;
  event_date?: string | null;
  error_message?: string | null;
  processed_at?: string | null;
  caption_clean?: string | null;
};

export type ContentEnrichmentStatus = {
  platform: PlatformName;
  provider: string;
  model: string;
  prompt_version: string;
  summary: ContentEnrichmentSummary;
  recent_items: ContentEnrichmentItem[];
};

export type ContentEnrichmentRunPayload = {
  platform: PlatformName;
  batch_count: number;
  batch_size: number;
};

export type ContentEnrichmentRunResponse = ContentEnrichmentStatus & {
  task_id: string;
  queued: boolean;
  requested_batches: number;
  batch_size: number;
};

export type CommentEnrichmentStep = "sentiment" | "emotion" | "embedding";
export type CommentEnrichmentStepStatus = "PENDING" | "PROCESSING" | "DONE" | "FAILED" | "SKIPPED";

export type CommentEnrichmentStepBreakdown = {
  pending: number;
  done: number;
  failed: number;
  skipped: number;
};

export type CommentEnrichmentSummary = {
  total_comments: number;
  pending_enrichment: number;
  processed: number;
  failed: number;
  skipped: number;
  sentiment: CommentEnrichmentStepBreakdown;
  emotion: CommentEnrichmentStepBreakdown;
  embedding: CommentEnrichmentStepBreakdown;
};

export type CommentEnrichmentJobStatus = {
  job_id: string;
  celery_task_id?: string | null;
  platform: PlatformName;
  run_mode: "AUTO" | "MANUAL";
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
  current_step?: string | null;
  processed: number;
  selected: number;
  failed: number;
  progress_percentage: number;
  requested_steps: CommentEnrichmentStep[];
  max_items: number;
  force_reprocess: boolean;
  retry_failed: boolean;
  started_at?: string | null;
  finished_at?: string | null;
  duration?: string | null;
  error_message?: string | null;
};

export type CommentEnrichmentItem = {
  comment_id: number;
  content_id: number;
  username?: string | null;
  comment_text?: string | null;
  sentiment?: "POSITIVE" | "NEUTRAL" | "NEGATIVE" | null;
  sentiment_score?: number | null;
  sentiment_model?: string | null;
  sentiment_status: CommentEnrichmentStepStatus;
  sentiment_error_message?: string | null;
  emotion?: string | null;
  emotion_score?: number | null;
  emotion_model?: string | null;
  emotion_status: CommentEnrichmentStepStatus;
  emotion_error_message?: string | null;
  embedding_model?: string | null;
  embedding_status: CommentEnrichmentStepStatus;
  embedding_error_message?: string | null;
  enrichment_version?: string | null;
  processed_at?: string | null;
  updated_at?: string | null;
};

export type CommentEnrichmentStatus = {
  platform: PlatformName;
  summary: CommentEnrichmentSummary;
  current_job?: CommentEnrichmentJobStatus | null;
  recent_items: CommentEnrichmentItem[];
};

export type CommentEnrichmentStatisticsResponse = {
  platform: PlatformName;
  summary: CommentEnrichmentSummary;
};

export type CommentEnrichmentRunPayload = {
  platform: PlatformName;
  max_items: number;
  steps: CommentEnrichmentStep[];
  force_reprocess: boolean;
};

export type CommentEnrichmentRunResponse = {
  task_id: string;
  job_id: string;
  queued: boolean;
  run_mode: "AUTO" | "MANUAL";
  requested_max_items: number;
  requested_steps: CommentEnrichmentStep[];
  force_reprocess: boolean;
  retry_failed: boolean;
  summary: CommentEnrichmentSummary;
  current_job?: CommentEnrichmentJobStatus | null;
};

export type IssueDetectionStep =
  | "generate_pending_embeddings"
  | "assign_existing_issues"
  | "cluster_pending_contents"
  | "generate_issues"
  | "generate_cluster_preview_issues"
  | "merge_issue_backfill"
  | "run_cluster_preview_pipeline"
  | "run_issue_detection_pipeline"
  | "update_issue_lifecycle"
  | "issue_metrics_refresh";

export type IssueDetectionRunPayload = {
  platform: PlatformName;
  batch_size: number;
  force_reprocess: boolean;
  backfill_mode: boolean;
};

export type IssueClusterGeneratePayload = IssueDetectionRunPayload & {
  cluster_run_id?: string | null;
  cluster_ids?: string[] | null;
};

export type IssueDetectionRunResponse = {
  task_id: string;
  queued: boolean;
  step: IssueDetectionStep;
  requested_batch_size: number;
  force_reprocess: boolean;
  backfill_mode: boolean;
  skipped?: number;
  metrics_calculated_at?: string | null;
};

export type IssueMergeBackfillResult = {
  processed_issues: number;
  candidate_pairs: number;
  auto_merged: number;
  do_not_merge: number;
  failed: number;
};

export type RejectedClusterSummary = {
  cluster_id: string;
  members: number;
  reason: string | null;
};

export type IssueDetectionJob = {
  job_id: string;
  celery_task_id?: string | null;
  platform: PlatformName;
  step: string;
  status: "RUNNING" | "SUCCEEDED" | "FAILED" | "RETRYING";
  payload: Record<string, unknown>;
  result?: Record<string, unknown> | null;
  error?: string | null;
  retry_count: number;
  input_token_count?: number | null;
  output_token_count?: number | null;
  started_at: string;
  finished_at?: string | null;
  updated_at: string;
};

export type IssueDetectionJobsResponse = {
  items: IssueDetectionJob[];
};

export type IssueMergeHistoryItem = {
  id: number;
  survivor_issue_id: number;
  survivor_issue_name: string;
  survivor_issue_status: string;
  source_issue_id: number;
  source_issue_name: string;
  source_issue_status: string;
  decision: "AUTO_MERGE" | "MERGE_CANDIDATE" | "DO_NOT_MERGE" | string;
  merge_score: number | null;
  shared_case_anchors: string[];
  conflict_reasons: string[];
  reason: string | null;
  created_at: string;
};

export type IssueMergeHistoryResponse = {
  items: IssueMergeHistoryItem[];
};

export type IssueDetectionSummary = {
  eligible_content_count: number;
  assigned_count: number;
  pending_count: number;
  processing_count: number;
  low_confidence_count: number;
  failed_count: number;
  embedding_completed_count: number;
};

export type IssueDetectionStatus = {
  platform: PlatformName;
  embedding_model: string;
  embedding_version: string;
  assignment_version: string;
  summary: IssueDetectionSummary;
};

export type IssueGrowthLevel = "RAPID" | "RISING" | "STABLE" | "DECLINING";
export type IssueSort = "recommended" | "fastest_growth" | "most_discussed" | "most_engaged" | "newest";

export type SocialIssueListItem = {
  id: number;
  issue_name: string;
  issue_scope: string;
  primary_topic: string;
  subtopic: string | null;
  status: "ACTIVE" | "COOLING_DOWN" | "CLOSED" | "MERGED" | "SPLIT" | "DELETED";
  content_count: number;
  first_seen_at: string;
  last_seen_at: string;
  prompt_version: string;
  event_type: string | null;
  main_entity: string | null;
  location: string | null;
  event_date: string | null;
  canonical_event_summary: string | null;
  growth_level: IssueGrowthLevel;
  growth_rate: number;
  absolute_growth: number;
  current_window_count: number;
  previous_window_count: number;
  priority_score: number;
  metrics_calculated_at: string | null;
  growth_score: number | null;
  volume_score: number | null;
  engagement_score: number | null;
  recency_score: number | null;
};

export type SocialIssueListResponse = {
  items: SocialIssueListItem[];
};

export type SocialIssueDeleteResponse = {
  issue_id: number;
  status: "DELETED";
  released_content_count: number;
};

export type SocialIssueContentItem = {
  content_id: number;
  author_username: string | null;
  caption: string | null;
  published_at: string | null;
  content_url: string;
  issue_assignment_status: string;
  assigned_at: string | null;
  similarity: number | null;
  similarity_source: string | null;
  event_consistency_status: string | null;
  event_consistency_reasons: string[];
  cluster_id: string | null;
  primary_topic: string | null;
  subtopic: string | null;
  cluster_probability: number | null;
  cluster_outlier_score: number | null;
  main_entity: string | null;
  main_event: string | null;
  location: string | null;
  event_date: string | null;
};

export type SocialIssueClusterPoint = {
  content_id: number;
  x: number;
  y: number;
  issue_assignment_status: string;
  similarity: number | null;
  similarity_source: string | null;
  event_consistency_status: string | null;
  cluster_probability: number | null;
  cluster_outlier_score: number | null;
  author_username: string | null;
  caption: string | null;
};

export type SocialIssueClusterView = {
  method: string;
  centroid_x: number;
  centroid_y: number;
  points: SocialIssueClusterPoint[];
};

export type PendingClusterPreviewItem = {
  cluster_run_id: string | null;
  cluster_id: string;
  primary_topic: string;
  subtopic: string | null;
  status: string;
  generated_issue_id: number | null;
  rejection_reason: string | null;
  member_count: number;
  mean_similarity: number | null;
  min_similarity: number | null;
  p10_similarity: number | null;
  mean_cluster_probability: number | null;
  max_cluster_outlier_score: number | null;
  representative_captions: string[];
  cluster_view: SocialIssueClusterView | null;
};

export type PendingClusterPreviewMember = {
  content_id: number;
  author_username: string | null;
  caption: string | null;
  published_at: string | null;
  cluster_probability: number | null;
  cluster_outlier_score: number | null;
  issue_assignment_status: string | null;
  primary_topic: string | null;
  subtopic: string | null;
  main_entity: string | null;
  main_event: string | null;
  location: string | null;
  event_date: string | null;
};

export type PendingClusterPreviewDetail = PendingClusterPreviewItem & {
  members: PendingClusterPreviewMember[];
};

export type PendingClusterPreview = {
  cluster_run_id: string | null;
  created_at: string | null;
  range_start: string | null;
  range_end: string | null;
  backfill_mode: boolean | null;
  cluster_count: number;
  content_count: number;
  overall_view: SocialIssueClusterView | null;
  items: PendingClusterPreviewItem[];
};

export type SocialIssueClusterDiagnostics = {
  assigned_count: number;
  low_confidence_count: number;
  pending_count: number;
  failed_count: number;
  mean_similarity: number | null;
  min_similarity: number | null;
  p10_similarity: number | null;
  max_similarity: number | null;
  mean_cluster_probability: number | null;
  max_cluster_outlier_score: number | null;
  consistency_counts: Record<string, number>;
  similarity_source_counts: Record<string, number>;
};

export type SocialIssueDetail = {
  id: number;
  issue_name: string;
  issue_scope: string;
  primary_topic: string;
  subtopic: string | null;
  status: "ACTIVE" | "COOLING_DOWN" | "CLOSED" | "MERGED" | "SPLIT" | "DELETED";
  content_count: number;
  first_seen_at: string;
  last_seen_at: string;
  prompt_version: string;
  event_type: string | null;
  main_entity: string | null;
  location: string | null;
  event_date: string | null;
  canonical_event_summary: string | null;
  growth_level: IssueGrowthLevel;
  growth_rate: number;
  absolute_growth: number;
  current_window_count: number;
  previous_window_count: number;
  priority_score: number;
  metrics_calculated_at: string | null;
  growth_score: number | null;
  volume_score: number | null;
  engagement_score: number | null;
  recency_score: number | null;
  contents: SocialIssueContentItem[];
  cluster_view: SocialIssueClusterView | null;
  cluster_diagnostics: SocialIssueClusterDiagnostics | null;
};

export type SocialContentEnrichmentStatus =
  | "PENDING"
  | "PROCESSING"
  | "DONE"
  | "FAILED"
  | "SKIPPED";

export type ContentCommentEnrichmentStatus = "DISABLED" | "NOT_CRAWLED" | "PENDING" | "PARTIAL" | "DONE";
export type TargetCommentsCrawlMode = "ALL" | "MIN_COMMENT_COUNT";

export type SocialContentManagementFilters = {
  platform: PlatformName;
  page?: number;
  page_size?: number;
  published_from?: string | null;
  published_to?: string | null;
  should_enrich?: boolean | null;
  skip_reason?: string | null;
  primary_topic?: string | null;
  subtopic?: string | null;
  comment_crawl_enabled?: boolean | null;
  keyword?: string | null;
};

export type SocialContentManagementItem = {
  id: number;
  platform: PlatformName;
  author_username: string | null;
  caption: string | null;
  published_at: string | null;
  should_enrich: boolean | null;
  skip_reason: string | null;
  primary_topic: string | null;
  subtopic: string | null;
  main_entity: string | null;
  main_event: string | null;
  location: string | null;
  event_date: string | null;
  enrichment_status: SocialContentEnrichmentStatus;
  issue_id: number | null;
  issue_name: string | null;
  issue_scope: string | null;
  issue_status: string | null;
  issue_assignment_status: string | null;
  comment_count: number | null;
  comment_crawl_enabled: boolean;
  comment_crawl_status: string | null;
  comments_collected_count: number;
  stored_comment_count: number;
  analyzed_comment_count: number;
  comment_enrichment_status: ContentCommentEnrichmentStatus;
  target_comments_enabled: boolean | null;
  target_comments_crawl_mode: TargetCommentsCrawlMode | null;
  target_comments_min_count: number | null;
  last_comment_crawled_at: string | null;
  next_comment_crawl_at: string | null;
  comment_status_reason: string | null;
};

export type SocialContentManagementList = {
  items: SocialContentManagementItem[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
};

export type SocialContentManagementDetail = SocialContentManagementItem & {
  content_url: string;
  content_type: string | null;
  media_type: string | null;
  media_url: string | null;
  like_count: number | null;
  comment_count: number | null;
  share_count: number | null;
  view_count: number | null;
  repost_count: number | null;
  model_provider: string | null;
  model_name: string | null;
  prompt_version: string | null;
  raw_response: string | null;
  error_message: string | null;
  processed_at: string | null;
  input_token_count: number | null;
  output_token_count: number | null;
  raw_data: unknown;
};

export type SocialContentCommentItem = {
  id: number;
  content_id: number;
  username: string | null;
  comment_text: string | null;
  like_count: number | null;
  reply_count: number | null;
  commented_at: string | null;
  sentiment: string | null;
  sentiment_score: number | null;
  sentiment_status: CommentEnrichmentStepStatus;
  sentiment_error_message: string | null;
  emotion: string | null;
  emotion_score: number | null;
  emotion_status: CommentEnrichmentStepStatus;
  emotion_error_message: string | null;
  embedding_status: CommentEnrichmentStepStatus;
  embedding_error_message: string | null;
  enrichment_version: string | null;
  processed_at: string | null;
  updated_at: string | null;
};

export type SocialContentCommentList = {
  items: SocialContentCommentItem[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
};

export type SocialContentCommentDistributionItem = {
  label: string;
  count: number;
  percentage: number;
};

export type SocialContentCommentWordCloudItem = {
  word: string;
  count: number;
};

export type SocialContentCommentAnalysisTopComment = {
  id: number;
  username: string | null;
  comment_text: string | null;
  like_count: number | null;
  sentiment: string | null;
  emotion: string | null;
};

export type SocialContentCommentAnalysisClusterPoint = {
  comment_id: number;
  username: string | null;
  comment: string | null;
  like_count: number | null;
  sentiment: string | null;
  emotion: string | null;
  cluster_label: number;
  x: number;
  y: number;
};

export type SocialContentCommentRepresentativeComment = {
  comment_id: number;
  username: string | null;
  comment: string | null;
  like_count: number | null;
  sentiment: string | null;
  emotion: string | null;
  similarity: number | null;
};

export type SocialContentCommentClusterGroup = {
  cluster_label: number;
  name: string;
  comment_count: number;
  percentage: number;
  dominant_sentiment: string | null;
  dominant_emotion: string | null;
  sentiment_distribution: Record<string, number>;
  emotion_distribution: Record<string, number>;
  representative_comments: SocialContentCommentRepresentativeComment[];
};

export type SocialContentCommentAnalysisClusterSummary = {
  cluster_count: number;
  clustered_comments: number;
  noise_comments: number;
  unclustered_comments: number;
  unclustered_percentage: number;
};

export type SocialContentCommentAnalysis = {
  total_comments: number;
  analyzed_comments: number;
  sentiment_distribution: SocialContentCommentDistributionItem[];
  emotion_distribution: SocialContentCommentDistributionItem[];
  dominant_emotion: string | null;
  top_comments: SocialContentCommentAnalysisTopComment[];
  clusters: SocialContentCommentAnalysisClusterPoint[];
  cluster_summary: SocialContentCommentAnalysisClusterSummary;
  cluster_groups: SocialContentCommentClusterGroup[];
  word_cloud: SocialContentCommentWordCloudItem[];
  comment_embeddings_available: boolean;
};

export type ExtractionJobDetail = {
  job_id: string;
  job_type: string;
  status: string;
  assigned_worker?: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration: string | null;
};

export type ExtractionJobDetailList = {
  items: ExtractionJobDetail[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
};

export type ExtractionConfigColumn = {
  source_path: string;
  label: string;
};

export type ExtractionConfig = {
  id: string;
  platform: PlatformName;
  name: string;
  extraction_mode: ExtractionMode;
  candidate_selector: string;
  next_button_selector: string | null;
  columns: ExtractionConfigColumn[];
  created_at: string;
  updated_at: string;
};

export type ExtractionFieldOption = {
  table: "social_contents" | "social_comments" | "social_target_accounts";
  column: string;
  label: string;
};

export type SocialTargetAccountProfileSyncItem = {
  target_account_id: number;
  username: string;
  status: "succeeded" | "failed";
  message: string;
  target: SocialTargetAccount | null;
};

export type SocialTargetAccountProfileSyncResponse = {
  items: SocialTargetAccountProfileSyncItem[];
  synced_count: number;
  failed_count: number;
};
