import { FormEvent, useState } from "react";
import {
  createInstagramTargetAccount,
  deleteInstagramTargetAccount,
  type PlatformName,
  type InstagramTargetAccount,
} from "../lib/api";

type InstagramTargetAccountsPageProps = {
  platform: PlatformName;
  targets: InstagramTargetAccount[];
  onRefreshTargets: () => Promise<void>;
};

export default function InstagramTargetAccountsPage({
  platform,
  targets,
  onRefreshTargets,
}: InstagramTargetAccountsPageProps) {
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
      await createInstagramTargetAccount(platform, label, username);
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

  async function handleDeleteTarget(targetAccountId: string) {
    setBusy(true);
    setStatus("Menghapus target account...");
    try {
      await deleteInstagramTargetAccount(platform, targetAccountId);
      await onRefreshTargets();
      setStatus("Target account dihapus.");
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
            <p className="mini-label">Social Targets</p>
            <h3>Tambah target account</h3>
          </div>
        </div>

        <form className="job-form" onSubmit={handleCreateTarget}>
          <label htmlFor="target-label">Label</label>
          <input
            id="target-label"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="Mis. Narasi"
          />

          <label htmlFor="target-username">Username</label>
          <input
            id="target-username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="narasinewsroom"
          />

          <div className="actions">
            <button type="submit" disabled={busy}>
              Tambah Target
            </button>
            <button type="button" className="secondary" onClick={() => void onRefreshTargets()}>
              Refresh Targets
            </button>
          </div>
        </form>

        <p className="status-text">{status}</p>
      </article>

      <section className="accounts-grid">
        {targets.length ? (
          targets.map((target) => (
            <article key={target.id} className="panel account-card">
              <div className="panel-header">
                <div>
                  <p className="mini-label">Target</p>
                  <h3>{target.label}</h3>
                </div>
              </div>

              <div className="account-meta">
                <p className="status-text small">Username: @{target.username}</p>
                <p className="status-text small">URL: {target.target_url}</p>
              </div>

              <div className="actions">
                <button
                  type="button"
                  className="secondary"
                  onClick={() => void handleDeleteTarget(target.id)}
                  disabled={busy}
                >
                  Hapus Target
                </button>
              </div>
            </article>
          ))
        ) : (
          <article className="panel">
            <p className="empty-copy">Belum ada target account untuk platform ini.</p>
          </article>
        )}
      </section>
    </section>
  );
}
