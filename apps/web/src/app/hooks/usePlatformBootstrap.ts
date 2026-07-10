import { useState } from "react";

import type { PlatformName } from "../../lib/api";
import type { PageId } from "../../lib/app-helpers";

export function usePlatformBootstrap() {
  const [activePlatform, setActivePlatform] = useState<PlatformName>("instagram");
  const [activePage, setActivePage] = useState<PageId>("running-jobs");
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);

  return {
    activePlatform,
    setActivePlatform,
    activePage,
    setActivePage,
    isSidebarCollapsed,
    setIsSidebarCollapsed,
  };
}
