import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import { api } from "@/api/client";
import { useAuth } from "@/auth/AuthProvider";
import { ToastProvider } from "@/components/feedback/Toast";
import { AppLayout } from "@/components/layout/AppLayout";

vi.mock("@/auth/AuthProvider", () => ({ useAuth: vi.fn() }));

const mockUseAuth = vi.mocked(useAuth);

describe("AppLayout data-source banner", () => {
  let source: "demo" | "live";
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    source = "demo";
    mockUseAuth.mockReturnValue({
      status: "authenticated",
      user: {
        user_id: "00000000-0000-4000-8000-000000000001",
        name: "Asha Rao",
        email: "asha@example.test",
        role: "org_admin",
        email_verified: true,
        department_id: null,
        company: { company_id: "acme-demo", name: "Acme Demo" },
      },
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
      refreshMe: vi.fn(),
    });
    fetchMock = vi.fn(async () =>
      Response.json(
        {
          model_version: "demo",
          events_per_sec: 20,
          p95_latency_ms: 100,
          consumer_lag: 0,
          scorer_replicas: 1,
        },
        { headers: { "X-Data-Source": source } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("shows the global notice for demo responses and hides it for live responses", async () => {
    await api.GET("/v1/system/stats");

    render(
      <MemoryRouter initialEntries={["/app"]}>
        <ToastProvider>
          <Routes>
            <Route path="/app" element={<AppLayout />}>
              <Route index element={<p>App home</p>} />
            </Route>
          </Routes>
        </ToastProvider>
      </MemoryRouter>,
    );

    const notice =
      "You're viewing demo data. Figures are illustrative, not measured performance.";
    expect(screen.getByText(notice)).toBeInTheDocument();

    source = "live";
    await api.GET("/v1/system/stats");
    await waitFor(() =>
      expect(screen.queryByText(notice)).not.toBeInTheDocument(),
    );
  });
});
