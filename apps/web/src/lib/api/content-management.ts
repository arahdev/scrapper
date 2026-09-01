import { request, requestBlob } from "./client";
import type {
  PlatformName,
  SocialContentCommentAnalysis,
  SocialContentCommentList,
  SocialContentManagementDetail,
  SocialContentManagementFilters,
  SocialContentManagementList,
} from "./types";

function appendQueryParam(params: URLSearchParams, key: string, value: unknown) {
  if (value === undefined || value === null || value === "") {
    return;
  }
  params.set(key, String(value));
}

export function listManagedSocialContents(filters: SocialContentManagementFilters) {
  const params = new URLSearchParams();
  appendQueryParam(params, "platform", filters.platform);
  appendQueryParam(params, "page", filters.page);
  appendQueryParam(params, "page_size", filters.page_size);
  appendQueryParam(params, "published_from", filters.published_from);
  appendQueryParam(params, "published_to", filters.published_to);
  appendQueryParam(params, "should_enrich", filters.should_enrich);
  appendQueryParam(params, "skip_reason", filters.skip_reason);
  appendQueryParam(params, "primary_topic", filters.primary_topic);
  appendQueryParam(params, "subtopic", filters.subtopic);
  appendQueryParam(params, "comment_crawl_enabled", filters.comment_crawl_enabled);
  appendQueryParam(params, "keyword", filters.keyword?.trim());

  return request<SocialContentManagementList>(`/content-management/contents?${params.toString()}`);
}

export function getManagedSocialContentDetail(contentId: number, platform: PlatformName) {
  return request<SocialContentManagementDetail>(
    `/content-management/contents/${contentId}?platform=${encodeURIComponent(platform)}`,
  );
}

export function listManagedSocialContentComments(
  contentId: number,
  platform: PlatformName,
  pagination: { page?: number; page_size?: number; cluster_label?: number | null } = {},
) {
  const params = new URLSearchParams();
  appendQueryParam(params, "platform", platform);
  appendQueryParam(params, "page", pagination.page);
  appendQueryParam(params, "page_size", pagination.page_size);
  appendQueryParam(params, "cluster_label", pagination.cluster_label);

  return request<SocialContentCommentList>(
    `/content-management/contents/${contentId}/comments?${params.toString()}`,
  );
}

export function getManagedSocialContentCommentAnalysis(contentId: number, platform: PlatformName) {
  return request<SocialContentCommentAnalysis>(
    `/content-management/contents/${contentId}/comment-analysis?platform=${encodeURIComponent(platform)}`,
  );
}

export function getManagedSocialContentCommentWordCloudSvg(contentId: number, platform: PlatformName) {
  return requestBlob(
    `/content-management/contents/${contentId}/comment-wordcloud.svg?platform=${encodeURIComponent(platform)}`,
  );
}
