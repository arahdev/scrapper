import { FormEvent, useState } from "react";

import { createUser, updateUserStatus, type AuthUser } from "../../../lib/api";
import { formatDate } from "../../../lib/app-helpers";
import { Button } from "../../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../../components/ui/card";
import { Input } from "../../../components/ui/input";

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

  return (
    <section className="mb-7">
      <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
        <div>
          <p className="mini-label">Access Control</p>
          <h3 className="m-0">User management</h3>
        </div>
        <p className="section-copy">
          Tambah admin baru dan kelola status aktif user tanpa kembali ke halaman login.
        </p>
      </div>

      <div className="grid gap-5 xl:grid-cols-[380px_minmax(0,1fr)]">
        <Card>
          <CardHeader className="panel-header">
            <div>
              <p className="mini-label">Create Admin</p>
              <CardTitle>Tambah user dashboard</CardTitle>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 pt-0">
            <form className="job-form" onSubmit={(event) => void handleCreateUser(event)}>
              <label className="grid gap-2" htmlFor="user-display-name">
                <span>Display Name</span>
                <Input
                  id="user-display-name"
                  autoComplete="name"
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                  placeholder="Mis. Ops Admin Malam"
                />
              </label>

              <label className="grid gap-2" htmlFor="user-email">
                <span>Email</span>
                <Input
                  id="user-email"
                  autoComplete="email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  required
                />
              </label>

              <label className="grid gap-2" htmlFor="user-password">
                <span>Password</span>
                <Input
                  id="user-password"
                  autoComplete="new-password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  minLength={12}
                  required
                />
              </label>

              <div className="actions">
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? "Processing..." : "Create Admin"}
                </Button>
                <Button type="button" variant="secondary" onClick={() => void onRefreshUsers()}>
                  Refresh Users
                </Button>
              </div>
            </form>

            <p className="status-text">{status}</p>
            <p className="status-text small">
              Password minimal 12 karakter dan harus mengandung huruf serta angka.
            </p>
          </CardContent>
        </Card>

        <section className="grid gap-4">
          {users.length ? (
            users.map((user) => {
              const isCurrentUser = user.id === currentUser.id;
              const isBusy = busyUserId === user.id;
              return (
                <Card key={user.id}>
                  <CardHeader className="panel-header">
                    <div>
                      <p className="mini-label">User</p>
                      <CardTitle>{user.display_name || user.email}</CardTitle>
                    </div>
                    <span className={`status-pill ${user.is_active ? "status-valid" : "status-need_relogin"}`}>
                      {user.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                  </CardHeader>
                  <CardContent className="grid gap-4 pt-0">
                    <div className="grid gap-1">
                      <p className="status-text small">Email: {user.email}</p>
                      <p className="status-text small">Role: {user.role}</p>
                      <p className="status-text small">Last Login: {formatDate(user.last_login_at)}</p>
                      <p className="status-text small">Created: {formatDate(user.created_at)}</p>
                    </div>

                    <div className="actions">
                      <Button
                        type="button"
                        variant="secondary"
                        onClick={() => void handleToggleUser(user)}
                        disabled={isBusy || isCurrentUser}
                      >
                        {user.is_active ? "Deactivate" : "Activate"}
                      </Button>
                      {isCurrentUser ? (
                        <p className="status-text small">User yang sedang login tidak bisa diubah dari kartu ini.</p>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              );
            })
          ) : (
            <Card>
              <CardContent className="p-6">
                <p className="empty-copy">Belum ada user terdaftar.</p>
              </CardContent>
            </Card>
          )}
        </section>
      </div>
    </section>
  );
}
