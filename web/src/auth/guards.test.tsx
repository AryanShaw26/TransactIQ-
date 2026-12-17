import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import { useAuth } from "@/auth/AuthProvider";
import { RequireAuth } from "@/auth/guards";

vi.mock("@/auth/AuthProvider", () => ({ useAuth: vi.fn() }));

const mockUseAuth = vi.mocked(useAuth);

describe("RequireAuth", () => {
  beforeEach(() => {
    mockUseAuth.mockReturnValue({
      status: "unauthenticated",
      user: null,
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
      refreshMe: vi.fn(),
    });
  });

  it("redirects unauthenticated users to login with their requested path", () => {
    render(
      <MemoryRouter initialEntries={["/app/transactions?decision=REVIEW"]}>
        <Routes>
          <Route
            path="/app/transactions"
            element={
              <RequireAuth>
                <div>Private page</div>
              </RequireAuth>
            }
          />
          <Route path="/login" element={<div>Login page</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Login page")).toBeInTheDocument();
    expect(screen.queryByText("Private page")).not.toBeInTheDocument();
  });
});
