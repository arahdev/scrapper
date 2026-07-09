import { useEffect, useState } from "react";

import {
  AUTH_TOKEN_STORAGE_KEY,
  bootstrapAdmin,
  clearStoredAuthTokens,
  fetchCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  persistAuthSession,
  REFRESH_TOKEN_STORAGE_KEY,
  type AuthUser,
} from "../lib/api";

type AuthStatus = "loading" | "authenticated" | "anonymous";

export function useAuthSession() {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadCurrentUser() {
      const token = window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
      const refreshToken = window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
      if (!token || !refreshToken) {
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

  async function bootstrap(email: string, password: string, displayName: string) {
    const response = await bootstrapAdmin({
      email,
      password,
      display_name: displayName.trim() || null,
    });
    persistAuthSession(response);
    setUser(response.user);
    setStatus("authenticated");
    setError(null);
  }

  async function signOut() {
    try {
      const refreshToken = window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
      if (refreshToken) {
        await logoutRequest(refreshToken);
      } else {
        await logoutRequest(null);
      }
    } catch {
      // Local sign-out still completes even if the API is unavailable.
    }
    clearStoredAuthTokens();
    setUser(null);
    setStatus("anonymous");
  }

  return {
    bootstrap,
    error,
    signIn,
    signOut,
    status,
    user,
  };
}
