import { Button, Card, Space, Typography } from "antd";

import AppLoadingScreen from "../app/components/AppLoadingScreen";
import OperationalApp from "../app/components/OperationalApp";
import { useAuthSession } from "../features/auth/hooks/useAuthSession";
import LoginPage from "../features/auth/pages/LoginPage";
import SetupAuthenticatorPage from "../features/auth/pages/SetupAuthenticatorPage";
import TwoFactorVerificationPage from "../features/auth/pages/TwoFactorVerificationPage";

const { Paragraph, Text, Title } = Typography;
const ADMIN_ONLY_MESSAGE = "Hanya admin yang boleh mengakses dashboard operasional.";

function isAdminRole(role: string) {
  return role.trim().toLowerCase() === "admin";
}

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

  if (!isAdminRole(user.role)) {
    return (
      <main className="centered-auth-shell">
        <Card className="glass-card" style={{ width: "100%", maxWidth: 420 }}>
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <div>
              <Text className="eyebrow-text">Access Control</Text>
              <Title level={3} style={{ marginTop: 8, marginBottom: 8 }}>
                Akses ditolak
              </Title>
              <Paragraph className="muted-paragraph" style={{ marginBottom: 0 }}>
                {ADMIN_ONLY_MESSAGE}
              </Paragraph>
            </div>
            <Text type="secondary">{user.email}</Text>
            <Button type="primary" block onClick={() => void signOut()}>
              Keluar
            </Button>
          </Space>
        </Card>
      </main>
    );
  }

  return <OperationalApp currentUser={user} onLogout={() => void signOut()} />;
}
