import type { PageId } from "../../lib/app-helpers";
import RunningJobsPage, { type RunningJobsPageProps } from "../../features/pipeline/pages/RunningJobsPage";
import PlatformAccountsPage, {
  type PlatformAccountsPageProps,
} from "../../features/platform-accounts/pages/PlatformAccountsPage";
import PlatformTargetAccountsPage, {
  type PlatformTargetAccountsPageProps,
} from "../../features/targets/pages/PlatformTargetAccountsPage";
import PlatformLabPage, { type PlatformLabPageProps } from "../../features/lab/pages/PlatformLabPage";
import ContentEnrichmentPage, {
  type ContentEnrichmentPageProps,
} from "../../features/content-enrichment/pages/ContentEnrichmentPage";
import CommentEnrichmentPage, {
  type CommentEnrichmentPageProps,
} from "../../features/comment-enrichment/pages/CommentEnrichmentPage";
import ContentManagementPage, {
  type ContentManagementPageProps,
} from "../../features/content-management/pages/ContentManagementPage";
import IssueDetectionPage, {
  type IssueDetectionPageProps,
} from "../../features/issue-detection/pages/IssueDetectionPage";
import GeoIntelligencePage, {
  type GeoIntelligencePageProps,
} from "../../features/geo-intelligence/pages/GeoIntelligencePage";
import UserManagementPage, {
  type UserManagementPageProps,
} from "../../features/user-management/pages/UserManagementPage";
import AdminSettingsPage, {
  type AdminSettingsPageProps,
} from "../../features/admin-settings/pages/AdminSettingsPage";

type OperationalPageContentProps = {
  activePage: PageId;
  accountsPageProps: PlatformAccountsPageProps;
  commentEnrichmentPageProps: CommentEnrichmentPageProps;
  contentEnrichmentPageProps: ContentEnrichmentPageProps;
  contentManagementPageProps: ContentManagementPageProps;
  geoIntelligencePageProps: GeoIntelligencePageProps;
  issueDetectionPageProps: IssueDetectionPageProps;
  labPageProps: PlatformLabPageProps;
  runningJobsPageProps: RunningJobsPageProps;
  targetsPageProps: PlatformTargetAccountsPageProps;
  adminSettingsPageProps: AdminSettingsPageProps;
  userManagementPageProps: UserManagementPageProps;
};

export default function OperationalPageContent({
  activePage,
  accountsPageProps,
  commentEnrichmentPageProps,
  contentEnrichmentPageProps,
  contentManagementPageProps,
  geoIntelligencePageProps,
  issueDetectionPageProps,
  labPageProps,
  runningJobsPageProps,
  targetsPageProps,
  adminSettingsPageProps,
  userManagementPageProps,
}: OperationalPageContentProps) {
  if (activePage === "running-jobs") {
    return <RunningJobsPage {...runningJobsPageProps} />;
  }

  if (activePage === "user-management") {
    return <UserManagementPage {...userManagementPageProps} />;
  }

  if (activePage === "admin-settings") {
    return <AdminSettingsPage {...adminSettingsPageProps} />;
  }

  if (activePage === "content-enrichment") {
    return <ContentEnrichmentPage {...contentEnrichmentPageProps} />;
  }

  if (activePage === "comment-enrichment") {
    return <CommentEnrichmentPage {...commentEnrichmentPageProps} />;
  }

  if (activePage === "issue-detection") {
    return <IssueDetectionPage {...issueDetectionPageProps} />;
  }

  if (activePage === "geo-intelligence") {
    return <GeoIntelligencePage {...geoIntelligencePageProps} />;
  }

  if (activePage === "content-management") {
    return <ContentManagementPage {...contentManagementPageProps} />;
  }

  if (activePage === "instagram-auth") {
    return <PlatformAccountsPage {...accountsPageProps} />;
  }

  if (activePage === "instagram-targets") {
    return <PlatformTargetAccountsPage {...targetsPageProps} />;
  }

  return <PlatformLabPage {...labPageProps} />;
}
