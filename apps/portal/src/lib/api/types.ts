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

export type SourceAccountItem = {
  account: string;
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
  enrichment_coverage: EnrichmentCoverage;
  engagement_over_time: AnalyticsPoint[];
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
