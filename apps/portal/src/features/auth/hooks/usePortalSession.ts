import { useCallback, useEffect, useState } from "react";
import {
  getCurrentUser,
  loginWithEmailPassword,
  loginWithGoogle,
  logout,
  refreshSession,
  startTotpSetup,
  verifyTotpLogin,
  verifyTotpSetup,
} from "@/lib/api/auth";
import { clearStoredAuthTokens, persistAuthSession } from "@/lib/api/client";
import type {
  AuthLoginResponse,
  AuthTotpSetupResponse,
  AuthTwoFactorRequiredResponse,
  PortalUser,
} from "@/lib/api/types";

type SessionStatus = "loading" | "authenticated" | "unauthenticated" | "totp_setup" | "totp_verification";

const TWO_FACTOR_CHALLENGE_STORAGE_KEY = "portal_two_factor_challenge";

function isTwoFactorRequiredResponse(response: AuthLoginResponse): response is AuthTwoFactorRequiredResponse {
  return "two_factor_required" in response && response.two_factor_required === true;
}

function statusForChallenge(challenge: AuthTwoFactorRequiredResponse["challenge"]): SessionStatus {
  return challenge === "setup" ? "totp_setup" : "totp_verification";
}

function clearStoredTwoFactorChallenge() {
  if (typeof window === "undefined") {
    return;
  }
  window.sessionStorage.removeItem(TWO_FACTOR_CHALLENGE_STORAGE_KEY);
}

function persistTwoFactorChallenge(challenge: AuthTwoFactorRequiredResponse) {
  if (typeof window === "undefined") {
    return;
  }
  window.sessionStorage.setItem(TWO_FACTOR_CHALLENGE_STORAGE_KEY, JSON.stringify(challenge));
}

function readStoredTwoFactorChallenge(): AuthTwoFactorRequiredResponse | null {
  if (typeof window === "undefined") {
    return null;
  }
  const rawChallenge = window.sessionStorage.getItem(TWO_FACTOR_CHALLENGE_STORAGE_KEY);
  if (!rawChallenge) {
    return null;
  }

  try {
    const challenge = JSON.parse(rawChallenge) as Partial<AuthTwoFactorRequiredResponse>;
    const expiresAt = challenge.expires_at ? new Date(challenge.expires_at).getTime() : 0;
    if (
      challenge.two_factor_required !== true ||
      (challenge.challenge !== "setup" && challenge.challenge !== "verify") ||
      !challenge.two_factor_token ||
      !challenge.user ||
      Number.isNaN(expiresAt) ||
      expiresAt <= Date.now()
    ) {
      clearStoredTwoFactorChallenge();
      return null;
    }
    return challenge as AuthTwoFactorRequiredResponse;
  } catch {
    clearStoredTwoFactorChallenge();
    return null;
  }
}

export function usePortalSession() {
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [user, setUser] = useState<PortalUser | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [twoFactorChallenge, setTwoFactorChallenge] = useState<AuthTwoFactorRequiredResponse | null>(null);

  const loadSession = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const currentUser = await getCurrentUser();
      clearStoredTwoFactorChallenge();
      setTwoFactorChallenge(null);
      setUser(currentUser);
      setStatus("authenticated");
      return currentUser;
    } catch {
      try {
        const refreshed = await refreshSession();
        persistAuthSession(refreshed);
        clearStoredTwoFactorChallenge();
        setTwoFactorChallenge(null);
        setUser(refreshed.user);
        setStatus("authenticated");
        return refreshed.user;
      } catch {
        const storedChallenge = readStoredTwoFactorChallenge();
        if (storedChallenge) {
          setTwoFactorChallenge(storedChallenge);
          setUser(storedChallenge.user);
          setStatus(statusForChallenge(storedChallenge.challenge));
          return storedChallenge.user;
        }
        clearStoredAuthTokens();
        setUser(null);
        setStatus("unauthenticated");
        return null;
      }
    }
  }, []);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  const completeAuthSession = useCallback((response: { access_token: string; refresh_token?: string | null; user: PortalUser }) => {
    clearStoredTwoFactorChallenge();
    setTwoFactorChallenge(null);
    persistAuthSession(response);
    setUser(response.user);
    setStatus("authenticated");
    setError(null);
    return response.user;
  }, []);

  const signInWithGoogle = useCallback(async (credential: string) => {
    setStatus("loading");
    setError(null);
    try {
      const response = await loginWithGoogle(credential);
      return completeAuthSession(response);
    } catch (sessionError) {
      const message = sessionError instanceof Error ? sessionError.message : "Login Google gagal.";
      clearStoredAuthTokens();
      setError(message);
      setUser(null);
      setStatus("unauthenticated");
      throw sessionError;
    }
  }, [completeAuthSession]);

  const signInWithEmailPassword = useCallback(async (email: string, password: string) => {
    setError(null);
    try {
      const response = await loginWithEmailPassword({ email, password });
      if (isTwoFactorRequiredResponse(response)) {
        clearStoredAuthTokens();
        persistTwoFactorChallenge(response);
        setTwoFactorChallenge(response);
        setUser(response.user);
        setStatus(statusForChallenge(response.challenge));
        return response.user;
      }
      return completeAuthSession(response);
    } catch (sessionError) {
      const message = sessionError instanceof Error ? sessionError.message : "Login email/password gagal.";
      clearStoredAuthTokens();
      clearStoredTwoFactorChallenge();
      setTwoFactorChallenge(null);
      setError(message);
      setUser(null);
      setStatus("unauthenticated");
      throw sessionError;
    }
  }, [completeAuthSession]);

  const requireTwoFactorChallenge = useCallback(
    (expected: AuthTwoFactorRequiredResponse["challenge"]) => {
      if (!twoFactorChallenge || twoFactorChallenge.challenge !== expected) {
        throw new Error("Session 2FA tidak valid. Silakan login ulang.");
      }
      return twoFactorChallenge;
    },
    [twoFactorChallenge],
  );

  const loadTwoFactorSetup = useCallback(async (): Promise<AuthTotpSetupResponse> => {
    const challenge = requireTwoFactorChallenge("setup");
    return startTotpSetup(challenge.two_factor_token);
  }, [requireTwoFactorChallenge]);

  const completeTwoFactorSetup = useCallback(async (code: string) => {
    const challenge = requireTwoFactorChallenge("setup");
    return completeAuthSession(await verifyTotpSetup(challenge.two_factor_token, code));
  }, [completeAuthSession, requireTwoFactorChallenge]);

  const completeTwoFactorVerification = useCallback(async (code: string) => {
    const challenge = requireTwoFactorChallenge("verify");
    return completeAuthSession(await verifyTotpLogin(challenge.two_factor_token, code));
  }, [completeAuthSession, requireTwoFactorChallenge]);

  const signOut = useCallback(async () => {
    try {
      await logout();
    } finally {
      clearStoredAuthTokens();
      clearStoredTwoFactorChallenge();
      setTwoFactorChallenge(null);
      setUser(null);
      setStatus("unauthenticated");
      setError(null);
    }
  }, []);

  return {
    completeTwoFactorSetup,
    completeTwoFactorVerification,
    error,
    loadSession,
    loadTwoFactorSetup,
    signInWithEmailPassword,
    signInWithGoogle,
    signOut,
    status,
    twoFactorUser: twoFactorChallenge?.user ?? null,
    user,
  };
}
