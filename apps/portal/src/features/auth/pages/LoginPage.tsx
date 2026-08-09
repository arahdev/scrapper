import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Space, Typography } from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";

import { GOOGLE_CLIENT_ID } from "@/lib/api/client";

type LoginPageProps = {
  error: string | null;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onGoogleCredential: (credential: string) => Promise<unknown>;
};

export default function LoginPage({ error, navigate, onGoogleCredential }: LoginPageProps) {
  const googleButtonRef = useRef<HTMLDivElement | null>(null);
  const [googleError, setGoogleError] = useState<string | null>(null);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !window.google?.accounts?.id || !googleButtonRef.current) {
      return;
    }

    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: (response) => {
        void onGoogleCredential(response.credential).then(() => navigate("/analytics", { replace: true })).catch((loginError) => {
          setGoogleError(loginError instanceof Error ? loginError.message : "Login Google gagal.");
        });
      },
    });
    window.google.accounts.id.renderButton(googleButtonRef.current, {
      theme: "outline",
      size: "large",
      text: "signin_with",
      shape: "rectangular",
      width: 300,
    });
  }, [navigate, onGoogleCredential]);

  return (
    <main className="login-page">
      <Card className="login-card">
        <Space direction="vertical" size={22} className="full-width">
          <button className="brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">m</span>
            <span>Social Intelligence</span>
          </button>
          <div>
            <Typography.Title level={1}>Masuk ke Analytics Portal</Typography.Title>
            <Typography.Paragraph>
              Gunakan akun Google terverifikasi untuk melihat dashboard analytics.
            </Typography.Paragraph>
          </div>
          <div ref={googleButtonRef} className="google-login-slot" />
          {!GOOGLE_CLIENT_ID ? (
            <Alert
              type="error"
              showIcon
              message="GOOGLE_OAUTH_CLIENT_ID belum tersedia di konfigurasi portal."
            />
          ) : null}
          {error || googleError ? <Alert type="error" showIcon message={error || googleError} /> : null}
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/")}>
            Kembali
          </Button>
        </Space>
      </Card>
    </main>
  );
}
