import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import OperationalPageContent from "./OperationalPageContent";

vi.mock("../../features/pipeline/pages/RunningJobsPage", () => ({
  default: () => <div>Running Jobs</div>,
}));
vi.mock("../../features/platform-accounts/pages/PlatformAccountsPage", () => ({
  default: () => <div>Accounts</div>,
}));
vi.mock("../../features/targets/pages/PlatformTargetAccountsPage", () => ({
  default: () => <div>Targets</div>,
}));
vi.mock("../../features/lab/pages/PlatformLabPage", () => ({
  default: () => <div>Lab</div>,
}));
vi.mock("../../features/content-enrichment/pages/ContentEnrichmentPage", () => ({
  default: () => <div>Content Enrichment</div>,
}));
vi.mock("../../features/comment-enrichment/pages/CommentEnrichmentPage", () => ({
  default: () => <div>Comment Enrichment</div>,
}));
vi.mock("../../features/content-management/pages/ContentManagementPage", () => ({
  default: () => <div>Content Management</div>,
}));
vi.mock("../../features/issue-detection/pages/IssueDetectionPage", () => ({
  default: () => <div>Issue Detection</div>,
}));
vi.mock("../../features/geo-intelligence/pages/GeoIntelligencePage", () => ({
  default: ({ activePlatform }: { activePlatform: string }) => (
    <div>Geo Intelligence route {activePlatform}</div>
  ),
}));
vi.mock("../../features/user-management/pages/UserManagementPage", () => ({
  default: () => <div>User Management</div>,
}));
vi.mock("../../features/admin-settings/pages/AdminSettingsPage", () => ({
  default: () => <div>Admin Settings</div>,
}));

const commonProps = {
  accountsPageProps: {},
  commentEnrichmentPageProps: {},
  contentEnrichmentPageProps: {},
  contentManagementPageProps: {},
  issueDetectionPageProps: {},
  labPageProps: {},
  runningJobsPageProps: {},
  targetsPageProps: {},
  adminSettingsPageProps: {},
  userManagementPageProps: {},
};

describe("OperationalPageContent", () => {
  it("opens the Geo Intelligence page for the geo-intelligence route id", () => {
    render(
      <OperationalPageContent
        {...(commonProps as any)}
        activePage="geo-intelligence"
        geoIntelligencePageProps={{ activePlatform: "instagram", platforms: [] }}
      />,
    );

    expect(screen.getByText("Geo Intelligence route instagram")).toBeInTheDocument();
  });
});
