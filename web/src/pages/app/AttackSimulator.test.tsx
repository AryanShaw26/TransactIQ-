import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/feedback/Toast";
import { AttackSimulator } from "@/pages/app/AttackSimulator";

vi.mock("@/auth/AuthProvider", () => ({
  useAuth: () => ({
    user: {
      user_id: "00000000-0000-0000-0000-000000000001",
      name: "Analyst",
      email: "analyst@acme.in",
      role: "finance_user",
      email_verified: true,
      company: { company_id: "acme-corp", name: "Acme Corp" },
    },
    status: "authenticated",
  }),
}));

describe("AttackSimulator", () => {
  it("disables controls for non-admin users and explains why", () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ToastProvider>
            <AttackSimulator />
          </ToastProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByText(/Only Organization Admins can run attack simulations/i)).toBeInTheDocument();
    const buttons = screen.getAllByRole("button", { name: /Run attack/i });
    expect(buttons).toHaveLength(4);
    for (const btn of buttons) {
      expect(btn).toBeDisabled();
    }
    expect(screen.getByRole("slider", { name: /Stream rate/i })).toBeDisabled();
  });
});
