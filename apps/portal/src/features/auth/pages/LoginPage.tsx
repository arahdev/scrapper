import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Divider, Flex, Layout, Space, Spin, Typography } from "antd";
import { ArrowLeftOutlined, GoogleOutlined, SafetyOutlined } from "@ant-design/icons";

import { GOOGLE_CLIENT_ID } from "@/lib/api/client";

type LoginPageProps = {
  error: string | null;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onGoogleCredential: (credential: string) => Promise<unknown>;
};

export default function LoginPage({ error, navigate, onGoogleCredential }: LoginPageProps) {
  const googleButtonRef = useRef<HTMLDivElement | null>(null);
  const googleButtonRenderedRef = useRef(false);
  const [googleError, setGoogleError] = useState<string | null>(null);
  const [googleButtonRendered, setGoogleButtonRendered] = useState(false);
  const [googleReady, setGoogleReady] = useState(Boolean(window.google?.accounts?.id));
  const [googleTimedOut, setGoogleTimedOut] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || googleReady) {
      return;
    }

    let attempts = 0;
    const timer = window.setInterval(() => {
      attempts += 1;
      if (window.google?.accounts?.id) {
        setGoogleReady(true);
        window.clearInterval(timer);
        return;
      }
      if (attempts >= 80) {
        setGoogleTimedOut(true);
        window.clearInterval(timer);
      }
    }, 100);

    return () => window.clearInterval(timer);
  }, [googleReady]);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !googleReady || !window.google?.accounts?.id || !googleButtonRef.current || googleButtonRenderedRef.current) {
      return;
    }

    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: (response) => {
        setIsSubmitting(true);
        setGoogleError(null);
        void onGoogleCredential(response.credential)
          .then(() => navigate("/analytics", { replace: true }))
          .catch((loginError) => {
            setGoogleError(loginError instanceof Error ? loginError.message : "Login Google gagal.");
          })
          .finally(() => {
            setIsSubmitting(false);
          });
      },
    });
    googleButtonRef.current.innerHTML = "";
    window.google.accounts.id.renderButton(googleButtonRef.current, {
      theme: "outline",
      size: "large",
      text: "signin_with",
      shape: "rectangular",
      width: 320,
    });
    googleButtonRenderedRef.current = true;
    setGoogleButtonRendered(true);
  }, [googleReady, navigate, onGoogleCredential]);

  return (
    <Layout className="login-page">
      <Layout.Content className="login-content">
        <Card className="login-card">
          <Space direction="vertical" size={20} className="full-width">
            <Flex align="center" justify="space-between" gap={16} wrap>
              <button className="brand-button" onClick={() => navigate("/")}>
                <span className="brand-mark">m</span>
                <span>Social Intelligence</span>
              </button>
              <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate("/")}>
                Kembali
              </Button>
            </Flex>

            <div className="login-heading">
              <Typography.Text className="login-eyebrow">
                <SafetyOutlined /> Protected Analytics
              </Typography.Text>
              <Typography.Title level={1}>Masuk ke Analytics Portal</Typography.Title>
              <Typography.Paragraph>
                Gunakan akun Google terverifikasi untuk melihat dashboard analytics.
              </Typography.Paragraph>
            </div>

            <Card className="login-provider-card" size="small">
              <Flex align="center" justify="space-between" gap={12}>
                <Space>
                  <GoogleOutlined />
                  <Typography.Text strong>Google</Typography.Text>
                </Space>
                <Typography.Text type="secondary">OAuth 2.0</Typography.Text>
              </Flex>
              <div ref={googleButtonRef} className="google-login-slot" />
              {GOOGLE_CLIENT_ID && !googleButtonRendered ? (
                <Flex className="google-login-loading" align="center" gap={10}>
                  <Spin size="small" />
                  <Typography.Text type="secondary">Menyiapkan login Google...</Typography.Text>
                </Flex>
              ) : null}
            </Card>

            {!GOOGLE_CLIENT_ID ? (
              <Alert type="error" showIcon message="GOOGLE_OAUTH_CLIENT_ID belum tersedia di konfigurasi portal." />
            ) : null}
            {googleTimedOut ? (
              <Alert
                type="warning"
                showIcon
                message="Google Identity Services belum siap. Muat ulang halaman jika tombol login belum muncul."
              />
            ) : null}
            {isSubmitting ? <Alert type="info" showIcon message="Memverifikasi akun Google..." /> : null}
            {error || googleError ? <Alert type="error" showIcon message={error || googleError} /> : null}

            <Divider className="login-divider" />
            <Typography.Text type="secondary">
              Akses portal dilindungi dengan sesi aplikasi dan cookie HttpOnly.
            </Typography.Text>
          </Space>
        </Card>
      </Layout.Content>
    </Layout>
  );
}
