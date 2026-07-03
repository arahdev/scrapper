import { FormEvent, useState } from "react";

import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Input } from "../components/ui/input";

type LoginPageProps = {
  error: string | null;
  onBootstrap: (email: string, password: string, displayName: string) => Promise<void>;
  onLogin: (email: string, password: string) => Promise<void>;
};

type AuthMode = "login" | "bootstrap";

export default function LoginPage({ error, onBootstrap, onLogin }: LoginPageProps) {
  const [mode, setMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setLocalError(null);
    try {
      if (mode === "bootstrap") {
        await onBootstrap(email, password, displayName);
      } else {
        await onLogin(email, password);
      }
    } catch (submitError) {
      setLocalError(submitError instanceof Error ? submitError.message : String(submitError));
    } finally {
      setIsSubmitting(false);
    }
  }

  const visibleError = localError || error;

  return (
    <main className="grid min-h-screen place-items-center px-4 py-8">
      <Card className="w-full max-w-[440px] border-[var(--line)] bg-[rgba(255,255,252,0.9)] shadow-[0_24px_70px_rgba(41,58,43,0.14)]">
        <CardHeader className="space-y-2">
          <p className="mini-label">Analytics Console</p>
          <CardTitle>Operations Login</CardTitle>
          <p className="status-text">
            Masuk dengan admin account untuk mengakses dashboard operasional.
          </p>
        </CardHeader>
        <CardContent>
          <div className="mb-5 grid grid-cols-2 gap-2 rounded-full border border-[var(--line)] bg-white/70 p-1">
            <button
              type="button"
              className={`rounded-full px-4 py-2 text-sm font-semibold ${
                mode === "login" ? "bg-[var(--accent)] text-white" : "text-[var(--muted)]"
              }`}
              onClick={() => setMode("login")}
            >
              Login
            </button>
            <button
              type="button"
              className={`rounded-full px-4 py-2 text-sm font-semibold ${
                mode === "bootstrap" ? "bg-[var(--accent)] text-white" : "text-[var(--muted)]"
              }`}
              onClick={() => setMode("bootstrap")}
            >
              First Admin
            </button>
          </div>

          <form className="grid gap-4" onSubmit={(event) => void handleSubmit(event)}>
            {mode === "bootstrap" ? (
              <label className="grid gap-2" htmlFor="display-name">
                <span>Display Name</span>
                <Input
                  id="display-name"
                  autoComplete="name"
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                />
              </label>
            ) : null}
            <label className="grid gap-2" htmlFor="email">
              <span>Email</span>
              <Input
                id="email"
                autoComplete="email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label className="grid gap-2" htmlFor="password">
              <span>Password</span>
              <Input
                id="password"
                autoComplete={mode === "bootstrap" ? "new-password" : "current-password"}
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                minLength={mode === "bootstrap" ? 12 : 1}
                required
              />
            </label>

            {visibleError ? <p className="status-text text-[var(--danger)]">{visibleError}</p> : null}

            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? "Processing..." : mode === "bootstrap" ? "Create Admin" : "Login"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
