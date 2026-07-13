import { FormEvent, useState } from "react";
import { Alert, Button, Card, Flex, Form, Input, Typography } from "antd";

const { Paragraph, Text, Title } = Typography;

type LoginPageProps = {
  error: string | null;
  onLogin: (email: string, password: string) => Promise<void>;
};

export default function LoginPage({ error, onLogin }: LoginPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setLocalError(null);
    try {
      await onLogin(email, password);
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
              Operations Login
            </Title>
            <Paragraph className="muted-paragraph" style={{ marginBottom: 0 }}>
            Masuk dengan admin account untuk mengakses dashboard operasional.
            </Paragraph>
          </div>

          <Form layout="vertical" onSubmitCapture={(event) => void handleSubmit(event as FormEvent<HTMLFormElement>)}>
            <Form.Item label="Email" htmlFor="email">
              <Input
                id="email"
                autoComplete="email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </Form.Item>

            <Form.Item label="Password" htmlFor="password">
              <Input
                id="password"
                autoComplete="current-password"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </Form.Item>

            {visibleError ? <Alert type="error" showIcon message={visibleError} style={{ marginBottom: 16 }} /> : null}

            <Button type="primary" htmlType="submit" loading={isSubmitting} block>
              {isSubmitting ? "Processing..." : "Login"}
            </Button>
          </Form>
        </Flex>
      </Card>
    </main>
  );
}
