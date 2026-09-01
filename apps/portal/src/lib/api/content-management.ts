import { buildApiUrl, request, requestBlob } from "./client";
import type {
  PortalContentCommentResponse,
  PlatformName,
  SocialContentCommentAnalysis,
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

function isRemoteUrl(value: string) {
  return /^https?:\/\//i.test(value);
}

export function contentMediaDisplayUrl(mediaUrl: string) {
  if (isRemoteUrl(mediaUrl)) {
    return mediaUrl;
  }
  return buildApiUrl(`/public/content-management/media?url=${encodeURIComponent(mediaUrl)}`);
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
  appendQueryParam(params, "main_entity", filters.main_entity);
  appendQueryParam(params, "location", filters.location);
  appendQueryParam(params, "keyword", filters.keyword?.trim());
  appendQueryParam(params, "author_username", filters.author_username?.trim());

  return request<SocialContentManagementList>(`/portal/contents?${params.toString()}`);
}

export function getManagedSocialContentDetail(contentId: number, platform: PlatformName) {
  return request<SocialContentManagementDetail>(
    `/portal/contents/${contentId}?platform=${encodeURIComponent(platform)}`,
  );
}

export function listManagedSocialContentComments(
  contentId: number,
  platform: PlatformName,
  options: { page?: number; page_size?: number; cluster_label?: number | null } = {},
) {
  const params = new URLSearchParams();
  params.set("platform", platform);
  params.set("page", String(options.page ?? 1));
  params.set("page_size", String(options.page_size ?? 20));
  if (options.cluster_label !== null && options.cluster_label !== undefined) {
    params.set("cluster_label", String(options.cluster_label));
  }
  return request<PortalContentCommentResponse>(
    `/portal/contents/${contentId}/comments?${params.toString()}`,
  );
}

export function getManagedSocialContentCommentAnalysis(contentId: number, platform: PlatformName) {
  return request<SocialContentCommentAnalysis>(
    `/portal/contents/${contentId}/comment-analysis?platform=${encodeURIComponent(platform)}`,
  );
}

export function getManagedSocialContentCommentWordCloudSvg(contentId: number, platform: PlatformName) {
  return requestBlob(
    `/portal/contents/${contentId}/comment-wordcloud.svg?platform=${encodeURIComponent(platform)}`,
  );
}
