import { useCallback, useEffect, useState } from "react";
import { getCurrentUser, loginWithGoogle, logout, refreshSession } from "@/lib/api/auth";
import type { PortalUser } from "@/lib/api/types";

type SessionStatus = "loading" | "authenticated" | "unauthenticated";

export function usePortalSession() {
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [user, setUser] = useState<PortalUser | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSession = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const currentUser = await getCurrentUser();
      setUser(currentUser);
      setStatus("authenticated");
      return currentUser;
    } catch {
      try {
        const refreshed = await refreshSession();
        setUser(refreshed.user);
        setStatus("authenticated");
        return refreshed.user;
      } catch {
        setUser(null);
        setStatus("unauthenticated");
        return null;
      }
    }
  }, []);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  const signInWithGoogle = useCallback(async (credential: string) => {
    setStatus("loading");
    setError(null);
    try {
      const response = await loginWithGoogle(credential);
      setUser(response.user);
      setStatus("authenticated");
      return response.user;
    } catch (sessionError) {
      const message = sessionError instanceof Error ? sessionError.message : "Login Google gagal.";
      setError(message);
      setUser(null);
      setStatus("unauthenticated");
      throw sessionError;
    }
  }, []);

  const signOut = useCallback(async () => {
    try {
      await logout();
    } finally {
      setUser(null);
      setStatus("unauthenticated");
    }
  }, []);

  return {
    error,
    loadSession,
    signInWithGoogle,
    signOut,
    status,
    user,
  };
}
