import { useEffect, useState } from "react";

import {
  AUTH_TOKEN_STORAGE_KEY,
  bootstrapAdmin,
  fetchCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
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
        window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
        setUser(null);
        setStatus("anonymous");
        setError(loadError instanceof Error ? loadError.message : String(loadError));
      }
    }

    void loadCurrentUser();
  }, []);

  async function signIn(email: string, password: string) {
    const response = await loginRequest({ email, password });
    window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, response.access_token);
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
    window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, response.access_token);
    setUser(response.user);
    setStatus("authenticated");
    setError(null);
  }

  async function signOut() {
    try {
      await logoutRequest();
    } catch {
      // Stateless JWT logout is completed client-side even if the API is unavailable.
    }
    window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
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
