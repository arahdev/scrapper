import { FormEvent, useEffect, useState } from "react";
import { ReloadOutlined, SaveOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Flex, Form, InputNumber, Row, Space, Tooltip, Typography } from "antd";

import type { AdminSettings } from "../../../lib/api";

const { Paragraph, Text, Title } = Typography;

export type AdminSettingsPageProps = {
  settings: AdminSettings | null;
  isLoading: boolean;
  isUpdating: boolean;
  onRefreshSettings: () => Promise<void>;
  onUpdateContentMatureHours: (contentMatureHours: number) => Promise<AdminSettings>;
};

export default function AdminSettingsPage({
  settings,
  isLoading,
  isUpdating,
  onRefreshSettings,
  onUpdateContentMatureHours,
}: AdminSettingsPageProps) {
  const [contentMatureHours, setContentMatureHours] = useState<number>(2);
  const [status, setStatus] = useState("Atur konfigurasi runtime pipeline tanpa mengubah .env.");

  useEffect(() => {
    if (settings) {
      setContentMatureHours(settings.content_mature_hours);
    }
  }, [settings]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!Number.isInteger(contentMatureHours) || contentMatureHours < 1 || contentMatureHours > 24) {
      setStatus("Content mature hours harus angka bulat 1 sampai 24.");
      return;
    }
    setStatus("Menyimpan content maturity...");
    try {
      const updatedSettings = await onUpdateContentMatureHours(contentMatureHours);
      setContentMatureHours(updatedSettings.content_mature_hours);
      setStatus("Content maturity berhasil diperbarui.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    }
  }

  return (
    <section className="page-section">
      <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
        <div>
          <Text className="eyebrow-text">Runtime Configuration</Text>
          <Title level={3} className="section-title">
            Admin settings
          </Title>
        </div>
        <Paragraph className="section-copy">
          Konfigurasi ini disimpan di database dan dibaca ulang oleh pipeline saat job berjalan.
        </Paragraph>
      </Flex>

      <Row gutter={[18, 18]}>
        <Col xs={24} lg={10}>
          <Card
            className="panel-card"
            loading={isLoading && !settings}
            title={
              <>
                <Text className="eyebrow-text">Content Maturity</Text>
                <Title level={4} style={{ margin: "8px 0 0" }}>
                  Maturity delay
                </Title>
              </>
            }
          >
            <Form layout="vertical" onSubmitCapture={(event) => void handleSubmit(event as FormEvent<HTMLFormElement>)}>
              <Form.Item label="Content mature hours">
                <InputNumber
                  min={1}
                  max={24}
                  precision={0}
                  value={contentMatureHours}
                  onChange={(value) => setContentMatureHours(Number(value || 1))}
                  style={{ width: "100%" }}
                />
              </Form.Item>
              <Space wrap>
                <Tooltip title="Save Settings">
                  <Button
                    type="primary"
                    htmlType="submit"
                    icon={<SaveOutlined />}
                    loading={isUpdating}
                  >
                    Save
                  </Button>
                </Tooltip>
                <Tooltip title="Refresh Settings">
                  <Button
                    shape="circle"
                    icon={<ReloadOutlined />}
                    loading={isLoading}
                    onClick={() => void onRefreshSettings()}
                    aria-label="Refresh Settings"
                  />
                </Tooltip>
              </Space>
            </Form>

            <Alert type="info" showIcon message={status} style={{ marginTop: 16 }} />
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card className="panel-card" title="Current Runtime Values">
            <Flex vertical gap={12}>
              <Flex justify="space-between" gap={16} wrap>
                <Text type="secondary">Content mature hours</Text>
                <Text strong>{settings?.content_mature_hours ?? contentMatureHours} jam</Text>
              </Flex>
              <Flex justify="space-between" gap={16} wrap>
                <Text type="secondary">Allowed range</Text>
                <Text>1 sampai 24 jam</Text>
              </Flex>
              <Flex justify="space-between" gap={16} wrap>
                <Text type="secondary">Fallback default</Text>
                <Text>2 jam</Text>
              </Flex>
            </Flex>
          </Card>
        </Col>
      </Row>
    </section>
  );
}
