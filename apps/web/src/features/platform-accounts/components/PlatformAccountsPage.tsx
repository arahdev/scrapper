import { FormEvent, useState } from "react";
import { CheckCircleOutlined, CloseOutlined, DeleteOutlined, LoginOutlined, LogoutOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Flex,
  Form,
  Input,
  Row,
  Space,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import {
  cancelPlatformLogin,
  createPlatformAccount,
  deletePlatformAccount,
  getPlatformLoginStatus,
  importPlatformSession,
  logoutPlatformSession,
  startPlatformLogin,
  type PlatformName,
  type SocialAccount,
} from "../../../lib/api";

const { Paragraph, Text, Title } = Typography;

type PlatformAccountsPageProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshAccounts: () => Promise<void>;
};

function sessionStatusTag(status: SocialAccount["session_status"]) {
  if (status === "VALID") {
    return <Tag color="success">{status}</Tag>;
  }
  if (status === "LOGIN_PENDING" || status === "LOGIN_SESSION_SAVED") {
    return <Tag color="processing">{status}</Tag>;
  }
  if (status === "IDLE") {
    return <Tag>{status}</Tag>;
  }
  return <Tag color="error">{status}</Tag>;
}

export default function PlatformAccountsPage({
  accounts,
  platform,
  selectedAccountId,
  onSelectAccount,
  onRefreshAccounts,
}: PlatformAccountsPageProps) {
  const [label, setLabel] = useState("");
  const [username, setUsername] = useState("");
  const [status, setStatus] = useState("Pilih account lalu login. Session valid akan dipakai otomatis, dan status account cukup dicek dari satu tombol.");
  const [busy, setBusy] = useState(false);
  const [loginOptionsAccountId, setLoginOptionsAccountId] = useState("");
  const [sessionDrafts, setSessionDrafts] = useState<Record<string, { sessionId: string; cookieHeader: string }>>({});

  async function withAccountAction(accountId: string, message: string, action: () => Promise<unknown>) {
    setBusy(true);
    setStatus(message);
    try {
      await onSelectAccount(accountId);
      await action();
      await onRefreshAccounts();
      setStatus("Aksi account selesai.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!label.trim()) {
      setStatus("Label account wajib diisi.");
      return;
    }
    setBusy(true);
    setStatus("Membuat account baru...");
    try {
      const account = await createPlatformAccount(platform, label, username);
      await onRefreshAccounts();
      await onSelectAccount(account.id);
      setLabel("");
      setUsername("");
      setStatus("Account berhasil dibuat.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteAccount(accountId: string) {
    setBusy(true);
    setStatus("Menghapus account...");
    try {
      await deletePlatformAccount(platform, accountId);
      await onRefreshAccounts();
      setStatus("Account dihapus.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  function getSessionDraft(accountId: string) {
    return sessionDrafts[accountId] ?? { sessionId: "", cookieHeader: "" };
  }

  function updateSessionDraft(accountId: string, field: "sessionId" | "cookieHeader", value: string) {
    setSessionDrafts((current) => ({
      ...current,
      [accountId]: {
        ...getSessionDraft(accountId),
        [field]: value,
      },
    }));
  }

  async function handleImportSession(accountId: string) {
    const draft = getSessionDraft(accountId);
    if (!draft.sessionId.trim() && !draft.cookieHeader.trim()) {
      setStatus("Isi minimal sessionid atau cookie header Instagram.");
      return;
    }

    await withAccountAction(accountId, "Mengimpor session cookie ke worker...", () =>
      importPlatformSession(platform, accountId, {
        sessionid: draft.sessionId.trim() || null,
        cookie_header: draft.cookieHeader.trim() || null,
      }),
    );
    setLoginOptionsAccountId("");
  }

  async function handleStartHeadlessLogin(accountId: string) {
    await withAccountAction(accountId, "Membuka browser login manual...", () =>
      startPlatformLogin(platform, accountId),
    );
    setLoginOptionsAccountId("");
  }

  function toggleLoginOptions(accountId: string) {
    setLoginOptionsAccountId((current) => (current === accountId ? "" : accountId));
  }

  return (
    <section className="page-section">
      <Row gutter={[18, 18]}>
        <Col xs={24} lg={8}>
          <Card
            className="panel-card"
            title={
              <>
                <Text className="eyebrow-text">Social Auth</Text>
                <Title level={4} style={{ margin: "8px 0 0" }}>
                  Tambah account baru
                </Title>
              </>
            }
          >
            <Form layout="vertical" onSubmitCapture={(event) => void handleCreateAccount(event as FormEvent<HTMLFormElement>)}>
              <Form.Item label="Label">
                <Input value={label} placeholder="Mis. Narasi Main" onChange={(event) => setLabel(event.target.value)} />
              </Form.Item>
              <Form.Item label="Username">
                <Input value={username} placeholder="narasinewsroom" onChange={(event) => setUsername(event.target.value)} />
              </Form.Item>
              <Space wrap>
                <Button type="primary" htmlType="submit" loading={busy}>
                  Tambah Account
                </Button>
                <Tooltip title="Refresh Accounts">
                  <Button shape="circle" icon={<ReloadOutlined />} onClick={() => void onRefreshAccounts()} aria-label="Refresh Accounts" />
                </Tooltip>
              </Space>
            </Form>

            <Alert type="info" showIcon message={status} style={{ marginTop: 16 }} />
          </Card>
        </Col>

        <Col xs={24} lg={16}>
          <Row gutter={[16, 16]}>
            {accounts.length ? (
              accounts.map((account) => {
                const isSelected = account.id === selectedAccountId;
                const isLoggedIn = account.session_status === "VALID";
                const showLoginOptions = loginOptionsAccountId === account.id;
                const sessionDraft = getSessionDraft(account.id);

                return (
                  <Col xs={24} xl={12} key={account.id}>
                    <Card
                      className="panel-card"
                      title={
                        <Flex justify="space-between" align="center" gap={12}>
                          <div>
                            <Text className="eyebrow-text">Account</Text>
                            <Title level={5} style={{ margin: "8px 0 0" }}>
                              {account.label}
                            </Title>
                          </div>
                          {sessionStatusTag(account.session_status)}
                        </Flex>
                      }
                    >
                      <Flex vertical gap={16}>
                        <div>
                          <Paragraph className="section-copy" style={{ marginBottom: 6 }}>
                            Username: {account.username ? `@${account.username}` : "-"}
                          </Paragraph>
                          <Paragraph className="section-copy" style={{ marginBottom: 0 }}>
                            Storage: {account.storage_state_path}
                          </Paragraph>
                        </div>

                        <Space wrap>
                          <Button
                            type={isSelected ? "primary" : "default"}
                            onClick={() => void onSelectAccount(account.id)}
                            disabled={busy}
                          >
                            {isSelected ? "Selected" : "Pilih Account"}
                          </Button>

                          {!isLoggedIn ? (
                            <>
                              <Button onClick={() => toggleLoginOptions(account.id)} disabled={busy}>
                                Login
                              </Button>
                              <Tooltip title="Cek Status">
                                <Button
                                  shape="circle"
                                  icon={<CheckCircleOutlined />}
                                  onClick={() =>
                                    void withAccountAction(account.id, "Mengecek status login/session account...", () =>
                                      getPlatformLoginStatus(platform, account.id),
                                    )
                                  }
                                  disabled={busy}
                                  aria-label="Cek Status"
                                />
                              </Tooltip>
                              <Tooltip title="Cancel Login">
                                <Button
                                  shape="circle"
                                  icon={<CloseOutlined />}
                                  onClick={() =>
                                    void withAccountAction(account.id, "Menutup browser login manual...", () =>
                                      cancelPlatformLogin(platform, account.id),
                                    )
                                  }
                                  disabled={busy}
                                  aria-label="Cancel Login"
                                />
                              </Tooltip>
                            </>
                          ) : (
                            <Tooltip title="Logout">
                              <Button
                                shape="circle"
                                icon={<LogoutOutlined />}
                                onClick={() =>
                                  void withAccountAction(account.id, "Menghapus session account...", () =>
                                    logoutPlatformSession(platform, account.id),
                                  )
                                }
                                disabled={busy}
                                aria-label="Logout"
                              />
                            </Tooltip>
                          )}

                          <Tooltip title="Hapus Account">
                            <Button danger shape="circle" icon={<DeleteOutlined />} onClick={() => void handleDeleteAccount(account.id)} disabled={busy} aria-label="Hapus Account" />
                          </Tooltip>
                        </Space>

                        {showLoginOptions ? (
                          <Card className="soft-panel" size="small" title="Login Options">
                            <Flex vertical gap={16}>
                              <Paragraph className="section-copy" style={{ marginBottom: 0 }}>
                                Pilih mode login untuk account ini.
                              </Paragraph>
                              <Space wrap>
                                <Button onClick={() => void handleStartHeadlessLogin(account.id)} disabled={busy}>
                                  Login Headless
                                </Button>
                                <Tooltip title="Tutup Opsi">
                                  <Button shape="circle" icon={<CloseOutlined />} onClick={() => setLoginOptionsAccountId("")} disabled={busy} aria-label="Tutup Opsi" />
                                </Tooltip>
                              </Space>
                              <Form layout="vertical">
                                <Form.Item label="Login via sessionid">
                                  <Input
                                    value={sessionDraft.sessionId}
                                    placeholder="sessionid dari cookie Instagram"
                                    onChange={(event) => updateSessionDraft(account.id, "sessionId", event.target.value)}
                                  />
                                </Form.Item>
                                <Form.Item label="Cookie header opsional" style={{ marginBottom: 12 }}>
                                  <Input.TextArea
                                    rows={4}
                                    value={sessionDraft.cookieHeader}
                                    placeholder="sessionid=...; csrftoken=...; ds_user_id=...;"
                                    onChange={(event) => updateSessionDraft(account.id, "cookieHeader", event.target.value)}
                                  />
                                </Form.Item>
                                <Button icon={<LoginOutlined />} onClick={() => void handleImportSession(account.id)} disabled={busy}>
                                  Import Session
                                </Button>
                              </Form>
                              <Alert
                                type="info"
                                showIcon
                                message={
                                  <span>
                                    Minimal isi <span className="inline-code">sessionid</span>. Agar hasil lebih mirip login browser,
                                    tambahkan <span className="inline-code">csrftoken</span>, <span className="inline-code">ds_user_id</span>, <span className="inline-code">mid</span>,
                                    dan cookie Instagram lain yang tersedia.
                                  </span>
                                }
                              />
                            </Flex>
                          </Card>
                        ) : null}
                      </Flex>
                    </Card>
                  </Col>
                );
              })
            ) : (
              <Col span={24}>
                <Card className="panel-card">
                  <Paragraph className="section-copy" style={{ marginBottom: 0 }}>
                    Belum ada account untuk platform ini.
                  </Paragraph>
                </Card>
              </Col>
            )}
          </Row>
        </Col>
      </Row>
    </section>
  );
}
