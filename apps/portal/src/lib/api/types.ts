export type ApiEnvelope<T> = {
  success: boolean;
  message: string;
  data: T;
  meta: unknown;
  errors: Array<{ field?: string | null; message: string; code: string }> | null;
};

export type PortalUser = {
  id: string;
  google_sub?: string | null;
  email: string;
  name?: string | null;
  display_name?: string | null;
  picture_url?: string | null;
  role: string;
  status: string;
  is_active: boolean;
  totp_enabled?: boolean;
  totp_verified_at?: string | null;
  last_login_at?: string | null;
  created_at: string;
  updated_at: string;
};

export type AuthTokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_at: string;
  refresh_expires_at: string;
  user: PortalUser;
};

export type AuthTwoFactorRequiredResponse = {
  two_factor_required: true;
  challenge: "setup" | "verify";
  two_factor_token: string;
  expires_at: string;
  user: PortalUser;
};

export type AuthLoginResponse = AuthTokenResponse | AuthTwoFactorRequiredResponse;

export type AuthTotpSetupResponse = {
  qr_code_data_url: string;
  issuer: string;
  account_name: string;
};

export type AnalyticsFilters = {
  date_from: string;
  date_to: string;
  platform?: string | null;
  topic?: string | null;
  entity?: string | null;
  location?: string | null;
  search?: string | null;
};

export type AnalyticsKpi = {
  key: string;
  label: string;
  value: number;
  previous_value: number | null;
  delta_percent?: number | null;
  delta_points?: number | null;
};

export type AnalyticsPoint = {
  date: string;
  contents: number;
  relevant: number;
  comments: number;
  engagement: number;
  likes: number;
  views: number;
  shares: number;
  reposts: number;
};

export type PortalGrowthMetric = {
  available: boolean;
  status: "available" | "unavailable";
  reason?: string | null;
  issue_id?: number | null;
  region_code?: string | null;
  region_name?: string | null;
  parent_code?: string | null;
  current_value?: number | null;
  previous_value?: number | null;
  absolute_growth?: number | null;
  growth_percent?: number | null;
  velocity?: number | null;
  velocity_1h?: number | null;
  velocity_6h?: number | null;
  velocity_24h?: number | null;
  warning_signal?: string | null;
  current_period_start?: string | null;
  current_period_end?: string | null;
  previous_period_start?: string | null;
  previous_period_end?: string | null;
};

export type BreakdownItem = {
  label: string;
  value: number;
  percent: number;
  relevant?: number;
  relevance_rate?: number;
  comments?: number;
  engagement?: number;
};

export type TopicTrendSeries = {
  topic: string;
  points: AnalyticsPoint[];
};

export type TopicMetricItem = {
  name: string;
  count: number;
  previous_count: number;
  growth_rate: number | null;
};

export type PortalTopicListResponse = {
  filters: AnalyticsFilters;
  items: TopicMetricItem[];
  available: boolean;
  reason?: string | null;
};

export type PortalTopicDetailResponse = {
  filters: AnalyticsFilters;
  topic: string;
  count: number;
  previous_count: number;
  growth_rate: number | null;
  subtopics: TopicMetricItem[];
  issues: SocialIssueListItem[];
  available: boolean;
  reason?: string | null;
};

export type AnalyticsEngagementResponse = {
  filters: AnalyticsFilters;
  items: AnalyticsPoint[];
};

export type SourceAccountItem = {
  account: string;
  platform?: string | null;
  content: number;
  relevant: number;
  relevance_rate: number;
  engagement: number;
};

export type EnrichmentCoverage = {
  relevant: number;
  skipped: number;
  pending: number;
  total: number;
  coverage_rate: number;
};

export type AnalyticsOptions = {
  platforms: string[];
  topics: string[];
  entities: string[];
  locations: string[];
};

export type AnalyticsOverview = {
  filters: AnalyticsFilters;
  options: AnalyticsOptions;
  kpis: AnalyticsKpi[];
  content_volume: AnalyticsPoint[];
  topic_distribution: BreakdownItem[];
  topic_trend: TopicTrendSeries[];
  top_entities: BreakdownItem[];
  top_locations: BreakdownItem[];
  top_sources: SourceAccountItem[];
  top_topics?: TopicMetricItem[];
  enrichment_coverage: EnrichmentCoverage;
  engagement_over_time: AnalyticsPoint[];
  issues?: SocialIssueListItem[];
  emerging_issues?: SocialIssueListItem[];
  top_issues?: SocialIssueListItem[];
  trending_issues?: SocialIssueListItem[];
  high_engagement_contents?: {
    items: HighEngagementContentItem[];
    available: boolean;
    reason?: string | null;
  };
  most_discussed_contents?: {
    items: HighEngagementContentItem[];
    available: boolean;
    reason?: string | null;
  };
  comment_coverage?: CommentEnrichmentSummary;
  geo_summary?: GeoIntelligenceSummary;
  geo_regions?: GeoRegionItem[];
  unavailable_metrics?: Array<{ available: boolean; status: string; reason: string }>;
};

export type AnalyticsBreakdownResponse = {
  filters: AnalyticsFilters;
  items: BreakdownItem[];
  total: number;
  page: number;
  page_size: number;
};

export type AnalyticsSourcesResponse = {
  filters: AnalyticsFilters;
  items: SourceAccountItem[];
  total: number;
  page: number;
  page_size: number;
};

export type AnalyticsEngagementResponse = {
  filters: AnalyticsFilters;
  items: AnalyticsPoint[];
};

export type ConversationSort = "most_discussed" | "most_negative" | "most_positive" | "most_polarized" | "recent";

export type ConversationDistributionItem = {
  label: string;
  count: number;
  percentage: number;
};

export type ConversationSentimentTrendPoint = {
  date: string;
  positive: number;
  negative: number;
  neutral: number;
  positive_percentage: number;
  negative_percentage: number;
  neutral_percentage: number;
};

export type ConversationSummary = {
  comments_analyzed: number;
  contents_analyzed: number;
  negative_sentiment_percentage: number;
  dominant_emotion: string | null;
};

export type FastestSentimentShift = {
  available: boolean;
  reason?: string | null;
  content_id?: number | null;
  platform?: PlatformName | null;
  source?: string | null;
  text_preview?: string | null;
  previous_negative_percentage?: number | null;
  current_negative_percentage?: number | null;
  delta_points?: number | null;
};

export type ConversationListItem = {
  content_id: number;
  source: string | null;
  platform: PlatformName;
  published_at: string | null;
  text_preview: string | null;
  content_url: string | null;
  analyzed_comments: number;
  sentiment: Record<"positive" | "negative" | "neutral", number>;
  sentiment_percentages: Record<"positive" | "negative" | "neutral", number>;
  dominant_emotion: string | null;
  cluster_count: number | null;
  polarization_score: number;
  polarization_level: "LOW" | "MEDIUM" | "HIGH" | null;
};

export type ConversationHighlights = {
  most_discussed: ConversationListItem | null;
  most_negative: ConversationListItem | null;
  most_positive: ConversationListItem | null;
  most_polarized: ConversationListItem | null;
  fastest_sentiment_shift: FastestSentimentShift;
};

export type ConversationListResponse = {
  filters: AnalyticsFilters;
  summary: ConversationSummary;
  highlights: ConversationHighlights;
  sentiment_distribution: ConversationDistributionItem[];
  emotion_distribution: ConversationDistributionItem[];
  sentiment_trend: ConversationSentimentTrendPoint[];
  items: ConversationListItem[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
};

export type PublicLandingSummary = {
  filters: AnalyticsFilters;
  kpis: AnalyticsKpi[];
  content_volume: AnalyticsPoint[];
  topic_distribution: BreakdownItem[];
  top_entities: BreakdownItem[];
  enrichment_coverage: EnrichmentCoverage;
  source_count: number;
  topic_count: number;
};

export type PlatformName = string;

export type IssueLifecycleFilter = "ACTIVE" | "COOLING_DOWN" | "CLOSED";
export type IssueLifecycleStatus = "ACTIVE" | "COOLING_DOWN" | "CLOSED" | "MERGED" | "SPLIT" | "DELETED" | string;
export type IssueGrowthLevel = "RAPID" | "RISING" | "STABLE" | "DECLINING";
export type IssueSort = "recommended" | "fastest_growth" | "most_discussed" | "most_engaged" | "newest";
export type IssueQuickFilter = "all" | "rapid_growth" | "active" | "cooling_down" | "closed";

export type SocialIssueListItem = {
  id: number;
  issue_name: string;
  issue_scope: string;
  primary_topic: string;
  subtopic: string | null;
  status: IssueLifecycleStatus;
  content_count: number;
  first_seen_at: string;
  last_seen_at: string;
  prompt_version?: string;
  event_type: string | null;
  main_entity: string | null;
  related_entities?: string[];
  location: string | null;
  primary_location?: string | null;
  locations?: string[];
  event_date: string | null;
  event_start_date?: string | null;
  event_end_date?: string | null;
  canonical_event_summary: string | null;
  member_count?: number;
  merged_into_issue_id?: number | null;
  growth_level?: IssueGrowthLevel;
  growth_rate?: number;
  absolute_growth?: number;
  current_window_count?: number;
  previous_window_count?: number;
  priority_score?: number;
  metrics_calculated_at?: string | null;
  growth?: PortalGrowthMetric | null;
};

export type SocialIssueListResponse = {
  items: SocialIssueListItem[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
};

export type SocialIssueContentItem = {
  content_id: number;
  author_username: string | null;
  caption: string | null;
  published_at: string | null;
  content_url: string;
  content_type: string | null;
  media_type: string | null;
  media_url: string | null;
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

export type SocialIssueDetail = SocialIssueListItem & {
  contents: SocialIssueContentItem[];
  analyzed_comment_count: {
    available: boolean;
    status: "available" | "unavailable" | string;
    reason?: string | null;
    value: number;
  };
  conversation: PortalIssueAudienceResponse;
  cluster_view: unknown | null;
  cluster_diagnostics: SocialIssueClusterDiagnostics | null;
};

export type PortalIssueSentimentTrendPoint = {
  date: string;
  positive: number;
  negative: number;
  neutral: number;
  positive_percentage: number;
  negative_percentage: number;
  neutral_percentage: number;
};

export type PortalIssueAudienceResponse = {
  available: boolean;
  status: "available" | "unavailable" | string;
  reason?: string | null;
  issue_id: number;
  total_comments: number;
  analyzed_comment_count: number;
  analyzed_content_count: number;
  negative_sentiment_percentage: number;
  dominant_emotion: string | null;
  sentiment_distribution: Record<string, number>;
  emotion_distribution: Record<string, number>;
  sentiment_trend: PortalIssueSentimentTrendPoint[];
  representative_comments: PortalRepresentativeComment[];
};

export type PortalIssueCommentsResponse = {
  available: boolean;
  status: "available" | "unavailable" | string;
  reason?: string | null;
  issue_id: number;
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  items: PortalRepresentativeComment[];
};

export type PortalIssueGeographicLocation = {
  name: string;
  latitude: number;
  longitude: number;
  content_count: number;
  content_ids: number[];
  content_percentage: number;
  analyzed_comments: number;
  negative_sentiment_percentage: number;
  dominant_sentiment: string | null;
  dominant_emotion: string | null;
};

export type PortalIssueGeographicResponse = {
  available: boolean;
  status: "available" | "unavailable" | string;
  reason?: string | null;
  issue_id: number;
  primary_location: string | null;
  geolocated_contents: number;
  total_issue_contents: number;
  locations: PortalIssueGeographicLocation[];
};

export type GeoRegionLevel = "province" | "regency" | "district" | "village";
export type GeoMapResolution = "POI" | "STREET" | "VILLAGE" | "DISTRICT" | "REGENCY_CITY" | "PROVINCE" | "COUNTRY";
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
  growth?: PortalGrowthMetric | null;
  top_issue?: SocialIssueListItem | null;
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
  fastest_growing_region?: PortalGrowthMetric | null;
};

export type GeoRegionsResponse = {
  filters: GeoIntelligenceFilters;
  level: GeoRegionLevel;
  items: GeoRegionItem[];
};

export type GeoRegionIssuesResponse = {
  level: GeoRegionLevel;
  region_code: string;
  items: SocialIssueListItem[];
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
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

export type SocialContentEnrichmentStatus = "PENDING" | "PROCESSING" | "DONE" | "FAILED" | "SKIPPED";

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
  main_entity?: string | null;
  location?: string | null;
  keyword?: string | null;
  author_username?: string | null;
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
};

export type HighEngagementContentItem = Pick<
  SocialContentManagementItem,
  "id" | "platform" | "author_username" | "caption" | "published_at" | "issue_name" | "location"
> & {
  content_type: string | null;
  engagement_score?: number | null;
  like_count?: number | null;
  comment_count?: number | null;
  media_type: string | null;
  media_url: string | null;
  repost_count?: number | null;
  share_count?: number | null;
  view_count?: number | null;
  audience_reaction_available?: boolean;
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
  audience_reaction_available?: boolean;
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

export type PortalRepresentativeComment = {
  comment_id: number | null;
  content_id: number | null;
  username: string | null;
  text: string | null;
  like_count?: number | null;
  commented_at?: string | null;
  sentiment: string | null;
  emotion: string | null;
};

export type PortalContentCommentResponse = {
  available: boolean;
  status: "available" | "unavailable" | string;
  reason?: string | null;
  content_id: number;
  total_comments: number;
  analyzed_comment_count: number;
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  items: PortalRepresentativeComment[];
  sentiment_distribution: Record<string, number>;
  emotion_distribution: Record<string, number>;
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

export type GeoContentItem = SocialContentManagementDetail & {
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

export type CommentEnrichmentStepStatus = "PENDING" | "PROCESSING" | "DONE" | "FAILED";

export type CommentEnrichmentStepBreakdown = {
  pending: number;
  done: number;
  failed: number;
};

export type CommentEnrichmentSummary = {
  total_comments: number;
  pending_enrichment: number;
  processed: number;
  failed: number;
  sentiment: CommentEnrichmentStepBreakdown;
  emotion: CommentEnrichmentStepBreakdown;
  embedding: CommentEnrichmentStepBreakdown;
};

export type CommentEnrichmentStatisticsResponse = {
  platform: PlatformName;
  summary: CommentEnrichmentSummary;
};
