import { useEffect, useMemo, useState } from "react";
import { Spin } from "antd";

import AnalyticsPortal from "./features/analytics/pages/AnalyticsPortal";
import LoginPage from "./features/auth/pages/LoginPage";
import LandingPage from "./features/landing/pages/LandingPage";
import SocialIntelligenceIcon from "./app/SocialIntelligenceIcon";
import { usePortalSession } from "./features/auth/hooks/usePortalSession";

function currentPath() {
  return window.location.pathname || "/";
}

function isAnalyticsPath(path: string) {
  return path === "/analytics" || path.startsWith("/analytics/");
}

export default function App() {
  const session = usePortalSession();
  const [path, setPath] = useState(currentPath);

  useEffect(() => {
    const handlePopState = () => setPath(currentPath());
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const navigate = useMemo(
    () =>
      (targetPath: string, options?: { replace?: boolean }) => {
        if (targetPath === currentPath()) {
          setPath(targetPath);
          return;
        }
        if (options?.replace) {
          window.history.replaceState({}, "", targetPath);
        } else {
          window.history.pushState({}, "", targetPath);
        }
        setPath(targetPath);
      },
    [],
  );

  useEffect(() => {
    if (session.status === "loading") {
      return;
    }
    if (path === "/login" && session.user) {
      navigate("/analytics", { replace: true });
    }
    if (isAnalyticsPath(path) && !session.user) {
      navigate("/login", { replace: true });
    }
  }, [navigate, path, session.status, session.user]);

  if (session.status === "loading") {
    return (
      <main className="portal-loading">
        <span className="brand-mark">
          <SocialIntelligenceIcon title="Memuat Social Intelligence Portal" />
        </span>
        <Spin />
      </main>
    );
  }

  if (isAnalyticsPath(path) && session.user) {
    return <AnalyticsPortal activePath={path} currentUser={session.user} navigate={navigate} onLogout={session.signOut} />;
  }

  if (path === "/login" && !session.user) {
    return <LoginPage error={session.error} navigate={navigate} onGoogleCredential={session.signInWithGoogle} />;
  }

  return <LandingPage isAuthenticated={Boolean(session.user)} navigate={navigate} />;
}
