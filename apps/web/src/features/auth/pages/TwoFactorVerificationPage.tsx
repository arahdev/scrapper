import { FormEvent, useState } from "react";
import { Alert, Button, Card, Flex, Form, Input, Typography } from "antd";

const { Paragraph, Text, Title } = Typography;

type TwoFactorVerificationPageProps = {
  error: string | null;
  userEmail: string | null;
  onCancel: () => void;
  onVerify: (code: string) => Promise<void>;
};

export default function TwoFactorVerificationPage({
  error,
  userEmail,
  onCancel,
  onVerify,
}: TwoFactorVerificationPageProps) {
  const [code, setCode] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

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
      <Card className="glass-card" style={{ width: "100%", maxWidth: 440 }}>
        <Flex vertical gap={24}>
          <div>
            <Text className="eyebrow-text">Analytics Console</Text>
            <Title level={3} style={{ marginTop: 8, marginBottom: 8 }}>
              Two-Factor Verification
            </Title>
            <Paragraph className="muted-paragraph" style={{ marginBottom: 0 }}>
              Masukkan kode 6 digit dari Authenticator untuk {userEmail || "admin account"}.
            </Paragraph>
          </div>

          <Form layout="vertical" onSubmitCapture={(event) => void handleSubmit(event as FormEvent<HTMLFormElement>)}>
            <Form.Item label="Kode OTP" htmlFor="totp-login-code">
              <Input
                id="totp-login-code"
                autoComplete="one-time-code"
                autoFocus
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
                {isSubmitting ? "Verifying..." : "Verify"}
              </Button>
            </Flex>
          </Form>
        </Flex>
      </Card>
    </main>
  );
}
