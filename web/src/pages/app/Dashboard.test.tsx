import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import { Dashboard } from "./Dashboard";

vi.mock("@/api/hooks/useAlerts", () => ({
  useAlerts: () => ({
    data: { pages: [{ items: [] }] },
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
}));

vi.mock("@/api/hooks/useAnalytics", () => ({
  useSummary: () => ({
    data: {
      flagged_pct: 0.2,
      flagged: 2,
      events: 10,
      open_alerts: 1,
      p95_latency_ms: 30,
      decision_mix: { APPROVE: 8, REVIEW: 1, BLOCK: 1 },
    },
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useSystemStats: () => ({
    data: { events_per_sec: 1 },
    isLoading: false,
  }),
  useTimeseries: () => ({
    data: { points: [] },
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
}));

vi.mock("@/api/hooks/useCompany", () => ({
  useCompanySettings: () => ({ data: { timezone: "Asia/Kolkata" } }),
}));

describe("Dashboard live data labels", () => {
  it("does not label authenticated dashboard metrics as demo data", () => {
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );

    expect(screen.getByText("Events / s")).toBeInTheDocument();
    expect(screen.getByText("Scoring latency in the selected window")).toBeInTheDocument();
    expect(screen.queryByText("Demo data")).not.toBeInTheDocument();
  });
});
