import { FormEvent, useState } from "react";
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
import { Button } from "../../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../../components/ui/card";
import { Input } from "../../../components/ui/input";

type PlatformAccountsPageProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshAccounts: () => Promise<void>;
};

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

  function updateSessionDraft(
    accountId: string,
    field: "sessionId" | "cookieHeader",
    value: string,
  ) {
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
    <section className="accounts-shell">
      <Card className="accounts-create-panel">
        <CardHeader className="panel-header">
          <div>
            <p className="mini-label">Social Auth</p>
            <CardTitle>Tambah account baru</CardTitle>
          </div>
        </CardHeader>

        <CardContent className="space-y-4 pt-0">
          <form className="job-form" onSubmit={handleCreateAccount}>
            <label className="grid gap-2" htmlFor="account-label">
              <span>Label</span>
              <Input
                id="account-label"
                value={label}
                onChange={(event) => setLabel(event.target.value)}
                placeholder="Mis. Narasi Main"
              />
            </label>

            <label className="grid gap-2" htmlFor="account-username">
              <span>Username</span>
              <Input
                id="account-username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="narasinewsroom"
              />
            </label>

            <div className="actions">
              <Button type="submit" disabled={busy}>
                Tambah Account
              </Button>
              <Button type="button" variant="secondary" onClick={() => void onRefreshAccounts()}>
                Refresh Accounts
              </Button>
            </div>
          </form>

          <p className="status-text">{status}</p>
        </CardContent>
      </Card>

      <section className="accounts-grid">
        {accounts.length ? (
          accounts.map((account) => {
            const isSelected = account.id === selectedAccountId;
            const isLoggedIn = account.session_status === "VALID";
            const showLoginOptions = loginOptionsAccountId === account.id;
            const sessionDraft = getSessionDraft(account.id);
            return (
              <Card
                key={account.id}
                className={`account-card ${isSelected ? "account-card-active" : ""}`}
              >
                <CardHeader className="panel-header">
                  <div>
                    <p className="mini-label">Account</p>
                    <CardTitle>{account.label}</CardTitle>
                  </div>
                  <span className={`status-pill status-${account.session_status.toLowerCase()}`}>
                    {account.session_status}
                  </span>
                </CardHeader>

                <CardContent className="pt-0">
                  <div className="account-meta">
                    <p className="status-text small">
                      Username: {account.username ? `@${account.username}` : "-"}
                    </p>
                    <p className="status-text small">Storage: {account.storage_state_path}</p>
                  </div>

                  <div className="button-grid-two">
                    <Button
                      variant={isSelected ? "default" : "secondary"}
                      onClick={() => void onSelectAccount(account.id)}
                      disabled={busy}
                    >
                      {isSelected ? "Selected" : "Pilih Account"}
                    </Button>
                    {!isLoggedIn ? (
                      <>
                        <Button
                          variant="secondary"
                          onClick={() => toggleLoginOptions(account.id)}
                          disabled={busy}
                        >
                          Login
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() =>
                            void withAccountAction(account.id, "Mengecek status login/session account...", () =>
                              getPlatformLoginStatus(platform, account.id),
                            )
                          }
                          disabled={busy}
                        >
                          Cek Status
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() =>
                            void withAccountAction(account.id, "Menutup browser login manual...", () =>
                              cancelPlatformLogin(platform, account.id),
                            )
                          }
                          disabled={busy}
                        >
                          Cancel Login
                        </Button>
                      </>
                    ) : (
                      <Button
                        variant="secondary"
                        onClick={() =>
                          void withAccountAction(account.id, "Menghapus session account...", () =>
                            logoutPlatformSession(platform, account.id),
                          )
                        }
                        disabled={busy}
                      >
                        Logout
                      </Button>
                    )}
                    <Button
                      variant="secondary"
                      onClick={() => void handleDeleteAccount(account.id)}
                      disabled={busy}
                    >
                      Hapus Account
                    </Button>
                  </div>

                  {showLoginOptions ? (
                    <div className="account-login-options">
                      <p className="status-text small">
                        Pilih mode login untuk account ini.
                      </p>

                      <div className="button-grid-two">
                        <Button
                          variant="secondary"
                          onClick={() => void handleStartHeadlessLogin(account.id)}
                          disabled={busy}
                        >
                          Login Headless
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() => setLoginOptionsAccountId("")}
                          disabled={busy}
                        >
                          Tutup Opsi
                        </Button>
                      </div>

                      <div className="job-form compact-form">
                        <label className="grid gap-2" htmlFor={`sessionid-${account.id}`}>
                          <span>Login via sessionid</span>
                          <Input
                            id={`sessionid-${account.id}`}
                            value={sessionDraft.sessionId}
                            onChange={(event) =>
                              updateSessionDraft(account.id, "sessionId", event.target.value)
                            }
                            placeholder="sessionid dari cookie Instagram"
                          />
                        </label>

                        <label className="grid gap-2" htmlFor={`cookie-header-${account.id}`}>
                          <span>Cookie header opsional</span>
                          <textarea
                            id={`cookie-header-${account.id}`}
                            value={sessionDraft.cookieHeader}
                            onChange={(event) =>
                              updateSessionDraft(account.id, "cookieHeader", event.target.value)
                            }
                            placeholder="sessionid=...; csrftoken=...; ds_user_id=...;"
                            rows={4}
                          />
                        </label>

                        <div className="actions">
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() => void handleImportSession(account.id)}
                            disabled={busy}
                          >
                            Import Session
                          </Button>
                        </div>

                        <p className="status-text small">
                          Minimal isi <code>sessionid</code>. Agar hasil lebih mirip login browser,
                          tambahkan <code>csrftoken</code>, <code>ds_user_id</code>, <code>mid</code>,
                          dan cookie Instagram lain yang tersedia.
                        </p>
                      </div>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            );
          })
        ) : (
          <Card>
            <CardContent className="p-6">
              <p className="empty-copy">Belum ada account untuk platform ini.</p>
            </CardContent>
          </Card>
        )}
      </section>
    </section>
  );
}
