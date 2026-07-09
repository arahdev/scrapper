import { useEffect, useState } from "react";

import {
  AUTH_TOKEN_STORAGE_KEY,
  clearStoredAuthTokens,
  fetchCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  persistAuthSession,
  type AuthUser,
} from "../../../lib/api";

type AuthStatus = "loading" | "authenticated" | "anonymous";

export function useAuthSession() {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadCurrentUser() {
      const token = window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
      if (!token) {
        setStatus("anonymous");
        return;
      }

      try {
        const currentUser = await fetchCurrentUser();
        setUser(currentUser);
        setStatus("authenticated");
        setError(null);
      } catch (loadError) {
        clearStoredAuthTokens();
        setUser(null);
        setStatus("anonymous");
        setError(loadError instanceof Error ? loadError.message : String(loadError));
      }
    }

    void loadCurrentUser();
  }, []);

  async function signIn(email: string, password: string) {
    const response = await loginRequest({ email, password });
    persistAuthSession(response);
    setUser(response.user);
    setStatus("authenticated");
    setError(null);
  }

  async function signOut() {
    try {
      await logoutRequest(null);
    } catch {
      // Local sign-out still completes even if the API is unavailable.
    }
    clearStoredAuthTokens();
    setUser(null);
    setStatus("anonymous");
  }

  return {
    error,
    signIn,
    signOut,
    status,
    user,
  };
}
