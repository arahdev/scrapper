import { FormEvent, useState } from "react";
import {
  createPlatformTargetAccount,
  deletePlatformTargetAccount,
  type PlatformName,
  type SocialTargetAccount,
} from "../lib/api";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";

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

  async function handleDeleteTarget(targetAccountId: string) {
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

  return (
    <section className="accounts-shell">
      <Card className="accounts-create-panel">
        <CardHeader className="panel-header">
          <div>
            <p className="mini-label">Social Targets</p>
            <CardTitle>Tambah target account</CardTitle>
          </div>
        </CardHeader>

        <CardContent className="space-y-4 pt-0">
          <form className="job-form" onSubmit={handleCreateTarget}>
            <label className="grid gap-2" htmlFor="target-label">
              <span>Label</span>
              <Input
                id="target-label"
                value={label}
                onChange={(event) => setLabel(event.target.value)}
                placeholder="Mis. Narasi"
              />
            </label>

            <label className="grid gap-2" htmlFor="target-username">
              <span>Username</span>
              <Input
                id="target-username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="narasinewsroom"
              />
            </label>

            <div className="actions">
              <Button type="submit" disabled={busy}>
                Tambah Target
              </Button>
              <Button type="button" variant="secondary" onClick={() => void onRefreshTargets()}>
                Refresh Targets
              </Button>
            </div>
          </form>
          <p className="status-text">{status}</p>
        </CardContent>
      </Card>

      <section className="accounts-grid">
        {targets.length ? (
          targets.map((target) => (
            <Card key={target.id} className="account-card">
              <CardHeader className="panel-header">
                <div>
                  <p className="mini-label">Target</p>
                  <CardTitle>{target.label}</CardTitle>
                </div>
              </CardHeader>

              <CardContent className="pt-0">
                <div className="account-meta">
                  <p className="status-text small">Username: @{target.username}</p>
                  <p className="status-text small">URL: {target.target_url}</p>
                </div>

                <div className="actions">
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => void handleDeleteTarget(target.id)}
                    disabled={busy}
                  >
                    Hapus Target
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))
        ) : (
          <Card>
            <CardContent className="p-6">
              <p className="empty-copy">Belum ada target account untuk platform ini.</p>
            </CardContent>
          </Card>
        )}
      </section>
    </section>
  );
}
