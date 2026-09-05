import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import AppRouter from "./AppRouter";
import type { AuthUser } from "../lib/api";

const { mockUseAuthSession } = vi.hoisted(() => ({
  mockUseAuthSession: vi.fn(),
}));

vi.mock("../features/auth/hooks/useAuthSession", () => ({
  useAuthSession: () => mockUseAuthSession(),
}));

vi.mock("../app/components/OperationalApp", () => ({
  default: () => <div>Operational App</div>,
}));

vi.mock("../features/auth/pages/LoginPage", () => ({
  default: () => <div>Login Page</div>,
}));

vi.mock("../features/auth/pages/SetupAuthenticatorPage", () => ({
  default: () => <div>Setup Authenticator</div>,
}));

vi.mock("../features/auth/pages/TwoFactorVerificationPage", () => ({
  default: () => <div>Two Factor Verification</div>,
}));

const baseUser: AuthUser = {
  id: "user-1",
  email: "tri@example.test",
  display_name: "tri niwsa",
  role: "user",
  is_active: true,
  last_login_at: null,
  created_at: "2026-09-05T00:00:00Z",
  updated_at: "2026-09-05T00:00:00Z",
};

function mockSession(overrides: Record<string, unknown>) {
  mockUseAuthSession.mockReturnValue({
    completeTwoFactorSetup: vi.fn(),
    completeTwoFactorVerification: vi.fn(),
    error: null,
    loadTwoFactorSetup: vi.fn(),
    signIn: vi.fn(),
    signOut: vi.fn(),
    status: "authenticated",
    twoFactorUser: null,
    user: baseUser,
    ...overrides,
  });
}

describe("AppRouter", () => {
  it("blocks non-admin users from mounting the operational app", () => {
    mockSession({ user: baseUser });

    render(<AppRouter />);

    expect(screen.getByText("Akses ditolak")).toBeInTheDocument();
    expect(screen.getByText("Hanya admin yang boleh mengakses dashboard operasional.")).toBeInTheDocument();
    expect(screen.queryByText("Operational App")).not.toBeInTheDocument();
  });

  it("renders the operational app for admin users", () => {
    mockSession({ user: { ...baseUser, role: "admin" } });

    render(<AppRouter />);

    expect(screen.getByText("Operational App")).toBeInTheDocument();
    expect(screen.queryByText("Akses ditolak")).not.toBeInTheDocument();
  });
});
