import { FormEvent, useState } from "react";
import {
  cancelPlatformLogin,
  createPlatformAccount,
  deletePlatformAccount,
  getPlatformLoginStatus,
  logoutPlatformSession,
  startPlatformLogin,
  type PlatformName,
  type SocialAccount,
} from "../lib/api";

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

  return (
    <section className="accounts-shell">
      <article className="panel accounts-create-panel">
        <div className="panel-header">
          <div>
            <p className="mini-label">Social Auth</p>
            <h3>Tambah account baru</h3>
          </div>
        </div>

        <form className="job-form" onSubmit={handleCreateAccount}>
          <label htmlFor="account-label">Label</label>
          <input
            id="account-label"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="Mis. Narasi Main"
          />

          <label htmlFor="account-username">Username</label>
          <input
            id="account-username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="narasinewsroom"
          />

          <div className="actions">
            <button type="submit" disabled={busy}>
              Tambah Account
            </button>
            <button type="button" className="secondary" onClick={() => void onRefreshAccounts()}>
              Refresh Accounts
            </button>
          </div>
        </form>

        <p className="status-text">{status}</p>
      </article>

      <section className="accounts-grid">
        {accounts.length ? (
          accounts.map((account) => {
            const isSelected = account.id === selectedAccountId;
            const isLoggedIn = account.session_status === "VALID";
            return (
              <article
                key={account.id}
                className={`panel account-card ${isSelected ? "account-card-active" : ""}`}
              >
                <div className="panel-header">
                  <div>
                    <p className="mini-label">Account</p>
                    <h3>{account.label}</h3>
                  </div>
                  <span className={`status-pill status-${account.session_status.toLowerCase()}`}>
                    {account.session_status}
                  </span>
                </div>

                <div className="account-meta">
                  <p className="status-text small">
                    Username: {account.username ? `@${account.username}` : "-"}
                  </p>
                  <p className="status-text small">Storage: {account.storage_state_path}</p>
                </div>

                <div className="button-grid-two">
                  <button
                    className={isSelected ? "" : "secondary"}
                    onClick={() => void onSelectAccount(account.id)}
                    disabled={busy}
                  >
                    {isSelected ? "Selected" : "Pilih Account"}
                  </button>
                  {!isLoggedIn ? (
                    <>
                      <button
                        className="secondary"
                        onClick={() =>
                          void withAccountAction(account.id, "Membuka browser login manual...", () =>
                            startPlatformLogin(platform, account.id),
                          )
                        }
                        disabled={busy}
                      >
                        Login
                      </button>
                      <button
                        className="secondary"
                        onClick={() =>
                          void withAccountAction(account.id, "Mengecek status login/session account...", () =>
                            getPlatformLoginStatus(platform, account.id),
                          )
                        }
                        disabled={busy}
                      >
                        Cek Status
                      </button>
                      <button
                        className="secondary"
                        onClick={() =>
                          void withAccountAction(account.id, "Menutup browser login manual...", () =>
                            cancelPlatformLogin(platform, account.id),
                          )
                        }
                        disabled={busy}
                      >
                        Cancel Login
                      </button>
                    </>
                  ) : (
                    <button
                      className="secondary"
                      onClick={() =>
                        void withAccountAction(account.id, "Menghapus session account...", () =>
                          logoutPlatformSession(platform, account.id),
                        )
                      }
                      disabled={busy}
                    >
                      Logout
                    </button>
                  )}
                  <button
                    className="secondary"
                    onClick={() => void handleDeleteAccount(account.id)}
                    disabled={busy}
                  >
                    Hapus Account
                  </button>
                </div>
              </article>
            );
          })
        ) : (
          <article className="panel">
            <p className="empty-copy">Belum ada account untuk platform ini.</p>
          </article>
        )}
      </section>
    </section>
  );
}
