import { FormEvent, useState } from "react";
import { CheckOutlined, PauseOutlined, ReloadOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Flex, Form, Row, Space, Table, Tag, Tooltip, Typography, Input } from "antd";
import type { ColumnsType } from "antd/es/table";

import { createUser, updateUserStatus, type AuthUser } from "../../../lib/api";
import { formatDate } from "../../../lib/app-helpers";

const { Paragraph, Text, Title } = Typography;

type UserManagementPageProps = {
  currentUser: AuthUser;
  users: AuthUser[];
  onRefreshUsers: () => Promise<void>;
};

export default function UserManagementPage({
  currentUser,
  users,
  onRefreshUsers,
}: UserManagementPageProps) {
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState(
    "Kelola user dashboard di sini. Form create admin menggantikan entry First Admin di halaman login.",
  );
  const [busyUserId, setBusyUserId] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleCreateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setStatus("Membuat admin baru...");
    try {
      await createUser({
        email,
        password,
        display_name: displayName.trim() || null,
        role: "admin",
      });
      setDisplayName("");
      setEmail("");
      setPassword("");
      await onRefreshUsers();
      setStatus("Admin baru berhasil dibuat.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleToggleUser(user: AuthUser) {
    setBusyUserId(user.id);
    setStatus(user.is_active ? "Menonaktifkan user..." : "Mengaktifkan user...");
    try {
      await updateUserStatus(user.id, { is_active: !user.is_active });
      await onRefreshUsers();
      setStatus(`Status user ${user.email} berhasil diperbarui.`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusyUserId(null);
    }
  }

  const columns: ColumnsType<AuthUser> = [
    {
      title: "User",
      key: "user",
      render: (_, user) => (
        <Flex vertical gap={4}>
          <strong>{user.display_name || user.email}</strong>
          <span>{user.email}</span>
        </Flex>
      ),
    },
    {
      title: "Role",
      dataIndex: "role",
      key: "role",
    },
    {
      title: "Status",
      key: "status",
      render: (_, user) => (
        <Tag color={user.is_active ? "success" : "default"}>{user.is_active ? "ACTIVE" : "INACTIVE"}</Tag>
      ),
    },
    {
      title: "Last Login",
      dataIndex: "last_login_at",
      key: "last_login_at",
      render: (value: string | null) => formatDate(value),
    },
    {
      title: "Created",
      dataIndex: "created_at",
      key: "created_at",
      render: (value: string) => formatDate(value),
    },
    {
      title: "Action",
      key: "action",
      render: (_, user) => {
        const isCurrentUser = user.id === currentUser.id;
        const isBusy = busyUserId === user.id;
        return (
          <Space direction="vertical" size="small">
            <Tooltip title={user.is_active ? "Deactivate" : "Activate"}>
              <Button
                shape="circle"
                icon={user.is_active ? <PauseOutlined /> : <CheckOutlined />}
                disabled={isBusy || isCurrentUser}
                onClick={() => void handleToggleUser(user)}
                aria-label={user.is_active ? "Deactivate" : "Activate"}
              />
            </Tooltip>
            {isCurrentUser ? (
              <Text type="secondary">User yang sedang login tidak bisa diubah dari tabel ini.</Text>
            ) : null}
          </Space>
        );
      },
    },
  ];

  return (
    <section className="page-section">
      <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
        <div>
          <Text className="eyebrow-text">Access Control</Text>
          <Title level={3} className="section-title">
            User management
          </Title>
        </div>
        <Paragraph className="section-copy">
          Tambah admin baru dan kelola status aktif user tanpa kembali ke halaman login.
        </Paragraph>
      </Flex>

      <Row gutter={[18, 18]}>
        <Col xs={24} lg={8}>
          <Card
            className="panel-card"
            title={
              <>
                <Text className="eyebrow-text">Create Admin</Text>
                <Title level={4} style={{ margin: "8px 0 0" }}>
                  Tambah user dashboard
                </Title>
              </>
            }
          >
            <Form layout="vertical" onSubmitCapture={(event) => void handleCreateUser(event as FormEvent<HTMLFormElement>)}>
              <Form.Item label="Display Name">
                <Input
                  autoComplete="name"
                  value={displayName}
                  placeholder="Mis. Ops Admin Malam"
                  onChange={(event) => setDisplayName(event.target.value)}
                />
              </Form.Item>
              <Form.Item label="Email">
                <Input autoComplete="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
              </Form.Item>
              <Form.Item label="Password">
                <Input.Password
                  autoComplete="new-password"
                  value={password}
                  minLength={12}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                />
              </Form.Item>
              <Space wrap>
                <Button type="primary" htmlType="submit" loading={isSubmitting}>
                  {isSubmitting ? "Processing..." : "Create Admin"}
                </Button>
                <Tooltip title="Refresh Users">
                  <Button shape="circle" icon={<ReloadOutlined />} onClick={() => void onRefreshUsers()} aria-label="Refresh Users" />
                </Tooltip>
              </Space>
            </Form>

            <Alert type="info" showIcon message={status} style={{ marginTop: 16 }} />
            <Paragraph className="section-copy" style={{ marginTop: 12, marginBottom: 0 }}>
              Password minimal 12 karakter dan harus mengandung huruf serta angka.
            </Paragraph>
          </Card>
        </Col>

        <Col xs={24} lg={16}>
          <Card className="panel-card" title="Registered Users">
            <Table<AuthUser>
              rowKey="id"
              columns={columns}
              dataSource={users}
              locale={{ emptyText: "Belum ada user terdaftar." }}
              pagination={{ pageSize: 10, showSizeChanger: false }}
              scroll={{ x: 860 }}
            />
          </Card>
        </Col>
      </Row>
    </section>
  );
}
