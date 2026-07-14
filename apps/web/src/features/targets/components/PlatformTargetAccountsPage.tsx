import { FormEvent, useState } from "react";
import { DeleteOutlined, ReloadOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Form, Input, Row, Space, Switch, Table, Tooltip, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  createPlatformTargetAccount,
  deletePlatformTargetAccount,
  updatePlatformTargetAccountCommentsEnabled,
  type PlatformName,
  type SocialTargetAccount,
} from "../../../lib/api";

const { Text, Title } = Typography;

type PlatformTargetAccountsPageProps = {
  platform: PlatformName;
  targets: SocialTargetAccount[];
  onRefreshTargets: () => Promise<void>;
};

export default function PlatformTargetAccountsPage({
  platform,
  targets,
  onRefreshTargets,
}: PlatformTargetAccountsPageProps) {
  const [label, setLabel] = useState("");
  const [username, setUsername] = useState("");
  const [status, setStatus] = useState("Daftarkan target account untuk platform aktif.");
  const [busy, setBusy] = useState(false);

  async function handleCreateTarget(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim()) {
      setStatus("Username target wajib diisi.");
      return;
    }
    setBusy(true);
    setStatus("Menyimpan target account...");
    try {
      await createPlatformTargetAccount(platform, label, username);
      await onRefreshTargets();
      setLabel("");
      setUsername("");
      setStatus("Target account berhasil ditambahkan.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteTarget(targetAccountId: number) {
    setBusy(true);
    setStatus("Menghapus target account...");
    try {
      await deletePlatformTargetAccount(platform, targetAccountId);
      await onRefreshTargets();
      setStatus("Target account dihapus.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleComments(target: SocialTargetAccount, nextValue: boolean) {
    setBusy(true);
    setStatus(`Memperbarui setting comments untuk @${target.username}...`);
    try {
      await updatePlatformTargetAccountCommentsEnabled(platform, target.id, nextValue);
      await onRefreshTargets();
      setStatus(
        `Stage comments untuk @${target.username} ${nextValue ? "diaktifkan" : "dinonaktifkan"}.`,
      );
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  const columns: ColumnsType<SocialTargetAccount> = [
    {
      title: "Label",
      key: "label",
      render: (_, target) => target.label || target.username,
    },
    {
      title: "Username",
      dataIndex: "username",
      key: "username",
      render: (value: string) => `@${value}`,
    },
    {
      title: "URL",
      dataIndex: "target_url",
      key: "target_url",
      render: (value: string) => <span className="table-cell-wrap">{value}</span>,
    },
    {
      title: "Comments Stage",
      key: "comments_enabled",
      render: (_, target) => (
        <Switch
          checked={target.comments_enabled !== false}
          checkedChildren="On"
          unCheckedChildren="Off"
          disabled={busy}
          onChange={(checked) => void handleToggleComments(target, checked)}
        />
      ),
    },
    {
      title: "Aksi",
      key: "action",
      render: (_, target) => (
        <Tooltip title="Hapus Target">
          <Button danger shape="circle" icon={<DeleteOutlined />} onClick={() => void handleDeleteTarget(target.id)} disabled={busy} aria-label="Hapus Target" />
        </Tooltip>
      ),
    },
  ];

  return (
    <section className="page-section">
      <Row gutter={[18, 18]}>
        <Col xs={24} lg={8}>
          <Card
            className="panel-card"
            title={
              <div className="panel-card-title">
                <Text className="eyebrow-text">Social Targets</Text>
                <Title level={4} className="panel-card-heading">
                  Tambah target account
                </Title>
              </div>
            }
          >
            <Form layout="vertical" onSubmitCapture={(event) => void handleCreateTarget(event as FormEvent<HTMLFormElement>)}>
              <Form.Item label="Label">
                <Input value={label} placeholder="Mis. Narasi" onChange={(event) => setLabel(event.target.value)} />
              </Form.Item>
              <Form.Item label="Username">
                <Input value={username} placeholder="narasinewsroom" onChange={(event) => setUsername(event.target.value)} />
              </Form.Item>
              <Space wrap>
                <Button type="primary" htmlType="submit" loading={busy}>
                  Tambah Target
                </Button>
                <Tooltip title="Refresh Targets">
                  <Button shape="circle" icon={<ReloadOutlined />} onClick={() => void onRefreshTargets()} aria-label="Refresh Targets" />
                </Tooltip>
              </Space>
            </Form>
            <Alert type="info" showIcon message={status} style={{ marginTop: 16 }} />
            <Alert
              type="info"
              showIcon
              message="Toggle comments per target ini bekerja sebagai override level account. Pipeline stage comments hanya jalan jika setting general aktif dan target account ini juga aktif."
              style={{ marginTop: 16 }}
            />
          </Card>
        </Col>

        <Col xs={24} lg={16}>
          <Card
            className="panel-card"
            title={
              <div className="panel-card-title">
                <Text className="eyebrow-text">Target List</Text>
                <Title level={4} className="panel-card-heading">
                  {platform === "instagram" ? "Daftar target Instagram" : "Daftar target"}
                </Title>
              </div>
            }
          >
            <Table<SocialTargetAccount>
              rowKey="id"
              columns={columns}
              dataSource={targets}
              locale={{ emptyText: "Belum ada target account untuk platform ini." }}
              pagination={{ pageSize: 10, showSizeChanger: false }}
              scroll={{ x: 760 }}
            />
          </Card>
        </Col>
      </Row>
    </section>
  );
}
