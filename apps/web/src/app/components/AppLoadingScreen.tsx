import { Card, Flex, Spin, Typography } from "antd";

const { Paragraph, Text } = Typography;

export default function AppLoadingScreen() {
  return (
    <main className="centered-auth-shell">
      <Card className="glass-card" style={{ width: "100%", maxWidth: 360 }}>
        <Flex vertical align="center" gap={12}>
          <Text className="eyebrow-text">Analytics Console</Text>
          <Spin size="large" />
          <Paragraph className="muted-paragraph" style={{ marginBottom: 0 }}>
            Checking session...
          </Paragraph>
        </Flex>
      </Card>
    </main>
  );
}
