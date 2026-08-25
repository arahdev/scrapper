import { useEffect, useRef, useState } from "react";
import type { ClipboardEvent, FormEvent, KeyboardEvent } from "react";
import { Alert, Button, Card, Col, Flex, Form, Input, Layout, Row, Space, Spin, Typography } from "antd";
import {
  ArrowLeftOutlined,
  CheckCircleOutlined,
  KeyOutlined,
  LineChartOutlined,
  QrcodeOutlined,
  SafetyOutlined,
} from "@ant-design/icons";

import SocialIntelligenceIcon from "@/app/SocialIntelligenceIcon";
import type { AuthTotpSetupResponse } from "@/lib/api/types";

const OTP_LENGTH = 6;

type OtpCodeInputProps = {
  autoFocus?: boolean;
  idPrefix: string;
  value: string;
  onChange: (value: string) => void;
};

function OtpCodeInput({ autoFocus = false, idPrefix, value, onChange }: OtpCodeInputProps) {
  const inputRefs = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length: OTP_LENGTH }, (_item, index) => value[index] ?? "");

  function focusDigit(index: number) {
    window.requestAnimationFrame(() => {
      inputRefs.current[index]?.focus();
      inputRefs.current[index]?.select();
    });
  }

  function emitDigits(nextDigits: string[]) {
    onChange(nextDigits.join("").slice(0, OTP_LENGTH));
  }

  function fillDigitsFrom(index: number, rawValue: string) {
    const numericValue = rawValue.replace(/\D/g, "").slice(0, OTP_LENGTH - index);
    if (!numericValue) {
      return;
    }

    const nextDigits = [...digits];
    numericValue.split("").forEach((digit, offset) => {
      nextDigits[index + offset] = digit;
    });
    emitDigits(nextDigits);
    focusDigit(Math.min(index + numericValue.length, OTP_LENGTH - 1));
  }

  function handleChange(index: number, rawValue: string) {
    if (rawValue.length > 1) {
      fillDigitsFrom(index, rawValue);
      return;
    }

    const digit = rawValue.replace(/\D/g, "");
    const nextDigits = [...digits];
    nextDigits[index] = digit;
    emitDigits(nextDigits);

    if (digit && index < OTP_LENGTH - 1) {
      focusDigit(index + 1);
    }
  }

  function handleKeyDown(index: number, event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Backspace" && !digits[index] && index > 0) {
      focusDigit(index - 1);
      return;
    }
    if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      focusDigit(index - 1);
      return;
    }
    if (event.key === "ArrowRight" && index < OTP_LENGTH - 1) {
      event.preventDefault();
      focusDigit(index + 1);
    }
  }

  function handlePaste(index: number, event: ClipboardEvent<HTMLInputElement>) {
    event.preventDefault();
    fillDigitsFrom(index, event.clipboardData.getData("text"));
  }

  return (
    <div className="otp-code-input" aria-label="Kode OTP 6 digit">
      {digits.map((digit, index) => (
        <input
          key={`${idPrefix}-${index}`}
          ref={(node) => {
            inputRefs.current[index] = node;
          }}
          aria-label={`Digit OTP ${index + 1}`}
          autoComplete={index === 0 ? "one-time-code" : "off"}
          autoFocus={autoFocus && index === 0}
          className="otp-code-digit"
          id={`${idPrefix}-${index + 1}`}
          inputMode="numeric"
          maxLength={1}
          pattern="[0-9]*"
          type="text"
          value={digit}
          onChange={(event) => handleChange(index, event.target.value)}
          onKeyDown={(event) => handleKeyDown(index, event)}
          onPaste={(event) => handlePaste(index, event)}
        />
      ))}
    </div>
  );
}

type AuthChallengePageProps = {
  error: string | null;
  mode: "setup" | "verify";
  navigate: (path: string, options?: { replace?: boolean }) => void;
  userEmail: string | null;
  onCancel: () => void;
  onLoadSetup: () => Promise<AuthTotpSetupResponse>;
  onVerify: (code: string) => Promise<unknown>;
};

export default function AuthChallengePage({
  error,
  mode,
  navigate,
  userEmail,
  onCancel,
  onLoadSetup,
  onVerify,
}: AuthChallengePageProps) {
  const [code, setCode] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [setup, setSetup] = useState<AuthTotpSetupResponse | null>(null);
  const [isLoadingSetup, setIsLoadingSetup] = useState(mode === "setup");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (mode !== "setup") {
      setIsLoadingSetup(false);
      setSetup(null);
      return;
    }

    let isMounted = true;
    setIsLoadingSetup(true);
    setLocalError(null);

    void onLoadSetup()
      .then((response) => {
        if (isMounted) {
          setSetup(response);
        }
      })
      .catch((setupError) => {
        if (isMounted) {
          setLocalError(setupError instanceof Error ? setupError.message : "Setup Authenticator gagal dibuat.");
        }
      })
      .finally(() => {
        if (isMounted) {
          setIsLoadingSetup(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [mode, onLoadSetup]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (code.length !== 6) {
      setLocalError("Masukkan kode OTP 6 digit.");
      return;
    }

    setIsSubmitting(true);
    setLocalError(null);
    try {
      await onVerify(code);
    } catch (verifyError) {
      setLocalError(verifyError instanceof Error ? verifyError.message : "Verifikasi OTP gagal.");
    } finally {
      setIsSubmitting(false);
    }
  }

  const visibleError = localError || error;
  const isSetup = mode === "setup";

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
                <Typography.Title level={1}>Protected intelligence workspace.</Typography.Title>
                <Typography.Paragraph>
                  Lengkapi verifikasi keamanan untuk mengakses issue, geographic insight, dan conversation intelligence.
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
                        {isSetup ? <QrcodeOutlined /> : <KeyOutlined />}
                      </span>
                      {isSetup ? "SETUP AUTHENTICATOR" : "TWO-FACTOR VERIFICATION"}
                    </Typography.Text>
                    <Typography.Title level={1}>{isSetup ? "Aktifkan Authenticator." : "Masukkan kode OTP."}</Typography.Title>
                    <Typography.Paragraph>
                      {isSetup
                        ? `Scan QR untuk ${userEmail || "akun portal"}, lalu masukkan kode 6 digit dari aplikasi Authenticator.`
                        : `Gunakan kode 6 digit dari aplikasi Authenticator untuk ${userEmail || "akun portal"}.`}
                    </Typography.Paragraph>
                  </div>

                  {isLoadingSetup ? (
                    <Flex justify="center" className="totp-loading">
                      <Spin />
                    </Flex>
                  ) : isSetup && !setup ? (
                    <Flex vertical gap={16}>
                      <Alert type="error" showIcon message={visibleError || "Setup Authenticator gagal dibuat."} />
                      <Button onClick={onCancel} block>
                        Batal
                      </Button>
                    </Flex>
                  ) : isSetup && setup ? (
                    <Flex vertical gap={18}>
                      <Flex justify="center">
                        <img
                          className="totp-qr-code"
                          src={setup.qr_code_data_url}
                          alt="Authenticator QR code"
                          width={220}
                          height={220}
                        />
                      </Flex>
                      <Form
                        layout="vertical"
                        onSubmitCapture={(event) => void handleSubmit(event as FormEvent<HTMLFormElement>)}
                      >
                        <Form.Item label="Account">
                          <Input value={setup.account_name || userEmail || ""} readOnly />
                        </Form.Item>
                        <Form.Item label="Kode OTP" htmlFor="portal-totp-setup-code-1">
                          <OtpCodeInput
                            autoFocus
                            idPrefix="portal-totp-setup-code"
                            value={code}
                            onChange={setCode}
                          />
                        </Form.Item>
                        {visibleError ? <Alert type="error" showIcon message={visibleError} className="auth-alert" /> : null}
                        <Flex gap={12}>
                          <Button onClick={onCancel} block>
                            Batal
                          </Button>
                          <Button type="primary" htmlType="submit" loading={isSubmitting} block>
                            Aktifkan 2FA
                          </Button>
                        </Flex>
                      </Form>
                    </Flex>
                  ) : (
                    <Form
                      layout="vertical"
                      onSubmitCapture={(event) => void handleSubmit(event as FormEvent<HTMLFormElement>)}
                    >
                      <Form.Item label="Kode OTP" htmlFor="portal-totp-login-code-1">
                        <OtpCodeInput
                          autoFocus
                          idPrefix="portal-totp-login-code"
                          value={code}
                          onChange={setCode}
                        />
                      </Form.Item>
                      {visibleError ? <Alert type="error" showIcon message={visibleError} className="auth-alert" /> : null}
                      <Flex gap={12}>
                        <Button onClick={onCancel} block>
                          Batal
                        </Button>
                        <Button type="primary" htmlType="submit" loading={isSubmitting} block>
                          Verifikasi
                        </Button>
                      </Flex>
                    </Form>
                  )}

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
