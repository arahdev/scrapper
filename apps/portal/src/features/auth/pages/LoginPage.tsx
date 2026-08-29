import { FormEvent, useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Col, Divider, Flex, Form, Input, Layout, Row, Space, Spin, Typography } from "antd";
import {
  ArrowLeftOutlined,
  CheckCircleOutlined,
  GoogleOutlined,
  LineChartOutlined,
  LockOutlined,
  MailOutlined,
  SafetyOutlined,
} from "@ant-design/icons";

import SocialIntelligenceIcon from "@/app/SocialIntelligenceIcon";
import { GOOGLE_CLIENT_ID } from "@/lib/api/client";

type LoginPageProps = {
  error: string | null;
  navigate: (path: string, options?: { replace?: boolean }) => void;
  onEmailPassword: (email: string, password: string) => Promise<unknown>;
  onGoogleCredential: (credential: string) => Promise<unknown>;
};

export default function LoginPage({ error, navigate, onEmailPassword, onGoogleCredential }: LoginPageProps) {
  const googleButtonRef = useRef<HTMLDivElement | null>(null);
  const googleButtonRenderedRef = useRef(false);
  const [email, setEmail] = useState("");
  const [emailLoginVisible, setEmailLoginVisible] = useState(false);
  const [password, setPassword] = useState("");
  const [googleError, setGoogleError] = useState<string | null>(null);
  const [googleButtonRendered, setGoogleButtonRendered] = useState(false);
  const [googleReady, setGoogleReady] = useState(Boolean(window.google?.accounts?.id));
  const [googleTimedOut, setGoogleTimedOut] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);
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

  async function handleEmailPasswordSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setPasswordError(null);
    setGoogleError(null);
    try {
      await onEmailPassword(email, password);
    } catch (loginError) {
      setPasswordError(loginError instanceof Error ? loginError.message : "Login email/password gagal.");
    } finally {
      setIsSubmitting(false);
    }
  }

  const visibleError = passwordError || googleError || error;

  return (
    <Layout className="login-page si-login-page">
      <Layout.Content>
        <Row className="si-login-grid">
          <Col xs={0} lg={13} className="si-login-visual-col">
            <section className="si-login-visual">
              <button className="brand-button si-login-brand" onClick={() => navigate("/")}>
                <span className="brand-mark">
                  <SocialIntelligenceIcon aria-hidden="true" focusable="false" />
                </span>
                <span>Social Intelligence</span>
              </button>
              <div>
                <Typography.Title level={1}>Understand what matters.</Typography.Title>
                <Typography.Paragraph>
                  Pantau isu, lokasi, percakapan publik, engagement, dan evidence content dari satu portal yang terhubung langsung dengan pipeline scraper Anda.
                </Typography.Paragraph>
                <div className="si-login-points">
                  <span>
                    <SafetyOutlined /> Authorized access
                  </span>
                  <span>
                    <LineChartOutlined /> Real-time monitoring
                  </span>
                  <span>
                    <CheckCircleOutlined /> Evidence-led insights
                  </span>
                </div>
              </div>
              <div className="si-login-preview">
                <div>
                  <span>Active Issues</span>
                  <strong>23</strong>
                </div>
                <div>
                  <span>Comments Analyzed</span>
                  <strong>48.7K</strong>
                </div>
                <div>
                  <span>Geo Hotspots</span>
                  <strong>34</strong>
                </div>
              </div>
            </section>
          </Col>

          <Col xs={24} lg={11} className="si-login-panel-col">
            <section className="login-content si-login-panel">
              <Card className="login-card si-login-card">
                <Space direction="vertical" size={20} className="full-width">
                  <div className="login-heading">
                    <Typography.Text className="login-eyebrow">
                      <span className="login-eyebrow-logo">
                        <SocialIntelligenceIcon aria-hidden="true" focusable="false" />
                      </span>
                      SOCIAL INTELLIGENCE
                    </Typography.Text>
                    <Typography.Title level={1}>Selamat datang kembali.</Typography.Title>
                    <Typography.Paragraph>
                      Masuk untuk mengakses Social Intelligence Portal dan melanjutkan eksplorasi issue, geographic insight, dan conversation intelligence di dalam tiap issue.
                    </Typography.Paragraph>
                  </div>

                  {GOOGLE_CLIENT_ID ? (
                    <Card className="login-provider-card" size="small">
                      <Flex align="center" justify="space-between" gap={12}>
                        <Space>
                          <GoogleOutlined />
                          <Typography.Text strong>Continue with Google</Typography.Text>
                        </Space>
                        <Typography.Text type="secondary">OAuth 2.0</Typography.Text>
                      </Flex>
                      <div ref={googleButtonRef} className="google-login-slot" />
                      {!googleButtonRendered ? (
                        <Flex className="google-login-loading" align="center" gap={10}>
                          <Spin size="small" />
                          <Typography.Text type="secondary">Menyiapkan login Google...</Typography.Text>
                        </Flex>
                      ) : null}
                    </Card>
                  ) : null}

                  <Divider className="login-divider">atau</Divider>

                  <div className="email-login-section">
                    {!emailLoginVisible ? (
                      <Button icon={<MailOutlined />} onClick={() => setEmailLoginVisible(true)} block>
                        Masuk dengan email
                      </Button>
                    ) : (
                      <Form
                        className="email-login-form"
                        layout="vertical"
                        onSubmitCapture={(event) => void handleEmailPasswordSubmit(event as FormEvent<HTMLFormElement>)}
                      >
                        <Form.Item label="Email" htmlFor="portal-login-email">
                          <Input
                            id="portal-login-email"
                            autoComplete="email"
                            autoFocus
                            inputMode="email"
                            placeholder="Masukkan email"
                            prefix={<MailOutlined />}
                            type="email"
                            value={email}
                            onChange={(event) => setEmail(event.target.value)}
                            required
                          />
                        </Form.Item>

                        <Form.Item label="Password" htmlFor="portal-login-password">
                          <Input.Password
                            id="portal-login-password"
                            autoComplete="current-password"
                            placeholder="Masukkan password"
                            prefix={<LockOutlined />}
                            value={password}
                            onChange={(event) => setPassword(event.target.value)}
                            required
                          />
                        </Form.Item>

                        <Button type="primary" htmlType="submit" loading={isSubmitting} block>
                          Login
                        </Button>
                      </Form>
                    )}
                  </div>

                  {googleTimedOut ? (
                    <Alert
                      type="warning"
                      showIcon
                      message="Google Identity Services belum siap. Muat ulang halaman jika tombol login belum muncul."
                    />
                  ) : null}
                  {isSubmitting ? <Alert type="info" showIcon message="Memverifikasi kredensial..." /> : null}
                  {visibleError ? <Alert type="error" showIcon message={visibleError} /> : null}

                  <Button type="link" icon={<ArrowLeftOutlined />} onClick={() => navigate("/")}>
                    Back to Home
                  </Button>
                </Space>
              </Card>
            </section>
          </Col>
        </Row>
      </Layout.Content>
    </Layout>
  );
}
