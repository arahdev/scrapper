import { FormEvent, useEffect, useState } from "react";
import { Alert, Button, Card, Flex, Form, Input, Spin, Typography } from "antd";

import type { AuthTotpSetupResponse } from "../../../lib/api";

const { Paragraph, Text, Title } = Typography;

type SetupAuthenticatorPageProps = {
  error: string | null;
  userEmail: string | null;
  onCancel: () => void;
  onLoadSetup: () => Promise<AuthTotpSetupResponse>;
  onVerify: (code: string) => Promise<void>;
};

export default function SetupAuthenticatorPage({
  error,
  userEmail,
  onCancel,
  onLoadSetup,
  onVerify,
}: SetupAuthenticatorPageProps) {
  const [setup, setSetup] = useState<AuthTotpSetupResponse | null>(null);
  const [code, setCode] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [isLoadingSetup, setIsLoadingSetup] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    let isMounted = true;

    async function loadSetup() {
      setIsLoadingSetup(true);
      setLocalError(null);
      try {
        const response = await onLoadSetup();
        if (isMounted) {
          setSetup(response);
        }
      } catch (setupError) {
        if (isMounted) {
          setLocalError(setupError instanceof Error ? setupError.message : String(setupError));
        }
      } finally {
        if (isMounted) {
          setIsLoadingSetup(false);
        }
      }
    }

    void loadSetup();

    return () => {
      isMounted = false;
    };
  }, [onLoadSetup]);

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
    } catch (submitError) {
      setLocalError(submitError instanceof Error ? submitError.message : String(submitError));
    } finally {
      setIsSubmitting(false);
    }
  }

  const visibleError = localError || error;

  return (
    <main className="centered-auth-shell">
      <Card className="glass-card" style={{ width: "100%", maxWidth: 520 }}>
        <Flex vertical gap={24}>
          <div>
            <Text className="eyebrow-text">Analytics Console</Text>
            <Title level={3} style={{ marginTop: 8, marginBottom: 8 }}>
              Setup Authenticator
            </Title>
            <Paragraph className="muted-paragraph" style={{ marginBottom: 0 }}>
              Hubungkan admin account dengan aplikasi Authenticator sebelum masuk ke dashboard operasional.
            </Paragraph>
          </div>

          {isLoadingSetup ? (
            <Flex justify="center" style={{ padding: "24px 0" }}>
              <Spin />
            </Flex>
          ) : setup ? (
            <Flex vertical gap={20}>
              <Flex justify="center">
                <img
                  src={setup.qr_code_data_url}
                  alt="Authenticator QR code"
                  width={220}
                  height={220}
                  style={{ border: "1px solid #d9d9d9", borderRadius: 8, padding: 12, background: "#fff" }}
                />
              </Flex>

              <Form layout="vertical" onSubmitCapture={(event) => void handleSubmit(event as FormEvent<HTMLFormElement>)}>
                <Form.Item label="Account">
                  <Input value={setup.account_name || userEmail || ""} readOnly />
                </Form.Item>

                <Form.Item label="Kode OTP" htmlFor="totp-setup-code">
                  <Input
                    id="totp-setup-code"
                    autoComplete="one-time-code"
                    inputMode="numeric"
                    maxLength={6}
                    placeholder="123456"
                    value={code}
                    onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                    required
                  />
                </Form.Item>

                {visibleError ? <Alert type="error" showIcon message={visibleError} style={{ marginBottom: 16 }} /> : null}

                <Flex gap={12}>
                  <Button onClick={onCancel} block>
                    Cancel
                  </Button>
                  <Button type="primary" htmlType="submit" loading={isSubmitting} block>
                    {isSubmitting ? "Verifying..." : "Activate 2FA"}
                  </Button>
                </Flex>
              </Form>
            </Flex>
          ) : (
            <Alert type="error" showIcon message={visibleError || "Setup Authenticator gagal dibuat."} />
          )}
        </Flex>
      </Card>
    </main>
  );
}
