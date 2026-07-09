import type { ReactNode } from "react";

import type { AuthUser, PlatformName, SocialPlatform } from "../../lib/api";
import { pageTitle, platformLabel, type PageId } from "../../lib/app-helpers";
import { Button } from "../../components/ui/button";
import { Select } from "../../components/ui/select";

type OperationalShellProps = {
  activePage: PageId;
  activePlatform: PlatformName;
  currentUser: AuthUser;
  children: ReactNode;
  healthEnvironment: string | null;
  healthStatus: string | null;
  isSidebarCollapsed: boolean;
  onLogout: () => void;
  onRefreshData: () => Promise<void>;
  onSetActivePage: (page: PageId) => void;
  onSetActivePlatform: (platform: PlatformName) => void;
  onToggleSidebar: () => void;
  platforms: SocialPlatform[];
};

const NAV_ITEMS: Array<{ id: PageId; label: string; kicker: string }> = [
  { id: "running-jobs", label: "Running Jobs", kicker: "01" },
  { id: "user-management", label: "User Management", kicker: "02" },
  { id: "instagram-auth", label: "Auth", kicker: "03" },
  { id: "instagram-lab", label: "Lab", kicker: "04" },
  { id: "instagram-targets", label: "Targets", kicker: "05" },
];

export default function OperationalShell({
  activePage,
  activePlatform,
  children,
  currentUser,
  healthEnvironment,
  healthStatus,
  isSidebarCollapsed,
  onLogout,
  onRefreshData,
  onSetActivePage,
  onSetActivePlatform,
  onToggleSidebar,
  platforms,
}: OperationalShellProps) {
  const platformNameLabel = platformLabel(activePlatform, platforms);

  return (
    <div
      className={`app-shell grid min-h-screen ${
        isSidebarCollapsed
          ? "lg:grid-cols-[96px_minmax(0,1fr)]"
          : "lg:grid-cols-[288px_minmax(0,1fr)]"
      }`}
    >
      <aside
        className={`app-sidebar top-0 flex h-auto flex-col gap-6 border-b border-white/10 bg-[linear-gradient(180deg,rgba(18,44,34,0.97)_0%,rgba(19,57,43,0.96)_100%)] px-[22px] py-7 text-[#eef5ef] lg:sticky lg:h-screen lg:border-b-0 lg:border-r lg:border-r-white/10 ${
          isSidebarCollapsed ? "sidebar-collapsed" : ""
        }`}
      >
        <div className="sidebar-header">
          <div className="sidebar-brand">
            <p className="eyebrow">Analytics Console</p>
            <h1>Operations</h1>
            <p className="sidebar-copy">
              Dashboard operasional untuk orchestrasi scraping, monitoring worker, dan lab eksplorasi extractor.
            </p>
          </div>
          <button
            type="button"
            className="sidebar-toggle"
            onClick={onToggleSidebar}
            aria-label={isSidebarCollapsed ? "Expand left sidebar" : "Collapse left sidebar"}
            aria-pressed={isSidebarCollapsed}
            title={isSidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {isSidebarCollapsed ? ">" : "<"}
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Primary">
          {NAV_ITEMS.map((item) => {
            const navLabel =
              item.id === "user-management" || item.id === "running-jobs"
                ? item.label
                : `${platformNameLabel} ${item.label}`;

            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${activePage === item.id ? "active" : ""}`}
                onClick={() => onSetActivePage(item.id)}
                title={navLabel}
              >
                <span className="nav-kicker">{item.kicker}</span>
                <span className="nav-label">{navLabel}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-status mt-auto rounded-[20px] border border-white/10 bg-white/5 p-4">
          <p className="mini-label">API</p>
          <p className="sidebar-metric">{healthStatus === "ok" ? "Healthy" : "Unknown"}</p>
          <p className="sidebar-subtle">Environment: {healthEnvironment || "loading"}</p>
          <div className="mt-4 border-t border-white/10 pt-4">
            <p className="mini-label">Signed In</p>
            <p className="m-0 truncate font-semibold">{currentUser.display_name || currentUser.email}</p>
            <p className="sidebar-subtle truncate">{currentUser.role}</p>
            <button
              type="button"
              className="mt-3 w-full rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/15"
              onClick={onLogout}
            >
              Logout
            </button>
          </div>
        </div>
      </aside>

      <main className="px-4 pb-8 pt-4 sm:px-[18px] sm:pb-10 sm:pt-5 lg:px-7 lg:pb-12 lg:pt-6">
        <header className="mb-6 flex flex-col items-stretch justify-between gap-4 lg:flex-row lg:items-start">
          <div>
            <p className="mini-label">Analytics Dashboard</p>
            <h2 className="m-0 text-[1.8rem] leading-none sm:text-[2.2rem] lg:text-[clamp(1.8rem,4vw,2.8rem)]">
              {pageTitle(activePage, activePlatform, platforms)}
            </h2>
          </div>
          <div className="flex items-center gap-3">
            {activePage !== "user-management" ? (
              <Select
                className="min-w-[180px] rounded-full border-[rgba(29,107,79,0.16)] bg-white/80 font-semibold text-[var(--accent-ink)] shadow-[0_10px_24px_rgba(25,44,32,0.06)]"
                value={activePlatform}
                onChange={(event) => onSetActivePlatform(event.target.value as PlatformName)}
              >
                {platforms.map((platform) => (
                  <option key={platform.name} value={platform.name}>
                    {platform.display_name}
                  </option>
                ))}
              </Select>
            ) : null}
            {activePage !== "instagram-lab" ? (
              <Button variant="secondary" type="button" onClick={() => void onRefreshData()}>
                Refresh Data
              </Button>
            ) : null}
          </div>
        </header>

        {children}
      </main>
    </div>
  );
}
