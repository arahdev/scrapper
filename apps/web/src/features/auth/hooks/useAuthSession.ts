import { useEffect, useState } from "react";

import {
  AUTH_TOKEN_STORAGE_KEY,
  clearStoredAuthTokens,
  fetchCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  persistAuthSession,
  startTotpSetup,
  verifyTotpLogin,
  verifyTotpSetup,
  type AuthLoginResponse,
  type AuthTotpSetupResponse,
  type AuthTwoFactorRequiredResponse,
  type AuthUser,
} from "../../../lib/api";

type AuthStatus = "loading" | "authenticated" | "anonymous" | "totp_setup" | "totp_verification";

const TWO_FACTOR_CHALLENGE_STORAGE_KEY = "analytics_two_factor_challenge";
const ADMIN_ONLY_ERROR = "Hanya admin yang boleh mengakses dashboard operasional.";

function isAdminUser(user: AuthUser): boolean {
  return user.role.trim().toLowerCase() === "admin";
}

function isTwoFactorRequiredResponse(
  response: AuthLoginResponse,
): response is AuthTwoFactorRequiredResponse {
  return "two_factor_required" in response && response.two_factor_required === true;
}

function statusForChallenge(challenge: AuthTwoFactorRequiredResponse["challenge"]): AuthStatus {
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

export function useAuthSession() {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [twoFactorChallenge, setTwoFactorChallenge] = useState<AuthTwoFactorRequiredResponse | null>(null);

  useEffect(() => {
    async function loadCurrentUser() {
      const token = window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
      if (token) {
        try {
          const currentUser = await fetchCurrentUser();
          if (!isAdminUser(currentUser)) {
            try {
              await logoutRequest(null);
            } catch {
              // Local sign-out still completes even if the API is unavailable.
            }
            clearStoredAuthTokens();
            clearStoredTwoFactorChallenge();
            setTwoFactorChallenge(null);
            setUser(null);
            setError(ADMIN_ONLY_ERROR);
            setStatus("anonymous");
            return;
          }
          clearStoredTwoFactorChallenge();
          setTwoFactorChallenge(null);
          setUser(currentUser);
          setStatus("authenticated");
          setError(null);
          return;
        } catch (loadError) {
          clearStoredAuthTokens();
          setUser(null);
          setError(loadError instanceof Error ? loadError.message : String(loadError));
        }
      }

      const storedChallenge = readStoredTwoFactorChallenge();
      if (storedChallenge) {
        setTwoFactorChallenge(storedChallenge);
        setUser(storedChallenge.user);
        setStatus(statusForChallenge(storedChallenge.challenge));
        setError(null);
        return;
      }

      setStatus("anonymous");
    }

    void loadCurrentUser();
  }, []);

  function completeAuthSession(response: { access_token: string; user: AuthUser }) {
    if (!isAdminUser(response.user)) {
      throw new Error(ADMIN_ONLY_ERROR);
    }
    clearStoredTwoFactorChallenge();
    setTwoFactorChallenge(null);
    persistAuthSession(response);
    setUser(response.user);
    setStatus("authenticated");
    setError(null);
  }

  function requireTwoFactorChallenge(expected: AuthTwoFactorRequiredResponse["challenge"]) {
    if (!twoFactorChallenge || twoFactorChallenge.challenge !== expected) {
      throw new Error("Session 2FA tidak valid. Silakan login ulang.");
    }
    return twoFactorChallenge;
  }

  async function signIn(email: string, password: string) {
    const response = await loginRequest({ email, password });
    if (isTwoFactorRequiredResponse(response)) {
      clearStoredAuthTokens();
      persistTwoFactorChallenge(response);
      setTwoFactorChallenge(response);
      setUser(response.user);
      setStatus(statusForChallenge(response.challenge));
      setError(null);
      return;
    }
    if (!isAdminUser(response.user)) {
      try {
        await logoutRequest(response.refresh_token);
      } catch {
        // Local sign-out still completes even if the API is unavailable.
      }
      clearStoredAuthTokens();
      clearStoredTwoFactorChallenge();
      setTwoFactorChallenge(null);
      setUser(null);
      setStatus("anonymous");
      setError(ADMIN_ONLY_ERROR);
      throw new Error(ADMIN_ONLY_ERROR);
    }
    completeAuthSession(response);
  }

  async function loadTwoFactorSetup(): Promise<AuthTotpSetupResponse> {
    const challenge = requireTwoFactorChallenge("setup");
    return startTotpSetup(challenge.two_factor_token);
  }

  async function completeTwoFactorSetup(code: string) {
    const challenge = requireTwoFactorChallenge("setup");
    completeAuthSession(await verifyTotpSetup(challenge.two_factor_token, code));
  }

  async function completeTwoFactorVerification(code: string) {
    const challenge = requireTwoFactorChallenge("verify");
    completeAuthSession(await verifyTotpLogin(challenge.two_factor_token, code));
  }

  async function signOut() {
    try {
      await logoutRequest(null);
    } catch {
      // Local sign-out still completes even if the API is unavailable.
    }
    clearStoredAuthTokens();
    clearStoredTwoFactorChallenge();
    setTwoFactorChallenge(null);
    setUser(null);
    setStatus("anonymous");
    setError(null);
  }

  return {
    completeTwoFactorSetup,
    completeTwoFactorVerification,
    error,
    loadTwoFactorSetup,
    signIn,
    signOut,
    status,
    twoFactorUser: twoFactorChallenge?.user ?? null,
    user,
  };
}
