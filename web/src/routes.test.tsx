import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import { ApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { AppRoutes } from "@/routes";

vi.mock("@/auth/AuthProvider", () => ({ useAuth: vi.fn() }));

const mockUseAuth = vi.mocked(useAuth);
const mockLogin = vi.fn();

describe("application routes", () => {
  beforeEach(() => {
    mockLogin.mockReset();
    mockUseAuth.mockReturnValue({
      status: "unauthenticated",
      user: null,
      login: mockLogin,
      register: vi.fn(),
      logout: vi.fn(),
      refreshMe: vi.fn(),
    });
  });

  it("mounts the public login page through the application route tree", async () => {
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(
      await screen.findByRole(
        "heading",
        { name: "Welcome back" },
        { timeout: 5000 },
      ),
    ).toBeInTheDocument();
  });

  it("shows a normalized API error on the login form", async () => {
    mockLogin.mockRejectedValueOnce(
      new ApiError("unauthorized", "Invalid email or password."),
    );
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await user.type(await screen.findByLabelText(/^Email/), "asha@example.com");
    await user.type(
      screen.getByLabelText(/^Password/),
      "Incorrect-Password-123",
    );
    await user.click(screen.getByRole("button", { name: "Log in" }));

    expect(
      await screen.findByText("Invalid email or password."),
    ).toBeInTheDocument();
  });
});
