import { useEffect, useMemo, useState } from "react";
import { Spin } from "antd";

import AnalyticsPortal from "./features/analytics/pages/AnalyticsPortal";
import AuthChallengePage from "./features/auth/pages/AuthChallengePage";
import LoginPage from "./features/auth/pages/LoginPage";
import LandingPage from "./features/landing/pages/LandingPage";
import SocialIntelligenceIcon from "./app/SocialIntelligenceIcon";
import { usePortalSession } from "./features/auth/hooks/usePortalSession";

function currentPath() {
  return window.location.pathname || "/";
}

function isAnalyticsPath(path: string) {
  return path === "/analytics" || path.startsWith("/analytics/") || path === "/portal/conversations";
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
    if (path === "/login" && session.status === "authenticated" && session.user) {
      navigate("/analytics", { replace: true });
    }
    if (isAnalyticsPath(path) && session.status === "unauthenticated" && !session.user) {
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

  if (session.status === "totp_setup") {
    return (
      <AuthChallengePage
        error={session.error}
        mode="setup"
        navigate={navigate}
        userEmail={session.twoFactorUser?.email ?? null}
        onCancel={() => void session.signOut()}
        onLoadSetup={session.loadTwoFactorSetup}
        onVerify={session.completeTwoFactorSetup}
      />
    );
  }

  if (session.status === "totp_verification") {
    return (
      <AuthChallengePage
        error={session.error}
        mode="verify"
        navigate={navigate}
        userEmail={session.twoFactorUser?.email ?? null}
        onCancel={() => void session.signOut()}
        onLoadSetup={session.loadTwoFactorSetup}
        onVerify={session.completeTwoFactorVerification}
      />
    );
  }

  if (isAnalyticsPath(path) && session.user) {
    return <AnalyticsPortal activePath={path} currentUser={session.user} navigate={navigate} onLogout={session.signOut} />;
  }

  if (path === "/login" && !session.user) {
    return (
      <LoginPage
        error={session.error}
        navigate={navigate}
        onEmailPassword={session.signInWithEmailPassword}
        onGoogleCredential={session.signInWithGoogle}
      />
    );
  }

  return <LandingPage isAuthenticated={Boolean(session.user)} navigate={navigate} />;
}
