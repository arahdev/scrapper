import AppLoadingScreen from "../app/components/AppLoadingScreen";
import OperationalApp from "../app/components/OperationalApp";
import { useAuthSession } from "../features/auth/hooks/useAuthSession";
import LoginPage from "../features/auth/pages/LoginPage";
import SetupAuthenticatorPage from "../features/auth/pages/SetupAuthenticatorPage";
import TwoFactorVerificationPage from "../features/auth/pages/TwoFactorVerificationPage";

export default function AppRouter() {
  const {
    completeTwoFactorSetup,
    completeTwoFactorVerification,
    error,
    loadTwoFactorSetup,
    signIn,
    signOut,
    status,
    twoFactorUser,
    user,
  } = useAuthSession();

  if (status === "loading") {
    return <AppLoadingScreen />;
  }

  if (status === "totp_setup") {
    return (
      <SetupAuthenticatorPage
        error={error}
        userEmail={twoFactorUser?.email ?? null}
        onCancel={() => void signOut()}
        onLoadSetup={loadTwoFactorSetup}
        onVerify={completeTwoFactorSetup}
      />
    );
  }

  if (status === "totp_verification") {
    return (
      <TwoFactorVerificationPage
        error={error}
        userEmail={twoFactorUser?.email ?? null}
        onCancel={() => void signOut()}
        onVerify={completeTwoFactorVerification}
      />
    );
  }

  if (!user) {
    return <LoginPage error={error} onLogin={signIn} />;
  }

  return <OperationalApp currentUser={user} onLogout={() => void signOut()} />;
}
