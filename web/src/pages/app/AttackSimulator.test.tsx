import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AttackSimulator } from "@/pages/app/AttackSimulator";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("AttackSimulator", () => {
  it("keeps all controls disabled and makes no network requests", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<AttackSimulator />);

    expect(
      screen
        .getAllByRole("button")
        .every((button) => (button as HTMLButtonElement).disabled),
    ).toBe(true);
    expect(
      screen.getByRole("slider", { name: "Stream rate in events per second" }),
    ).toBeDisabled();
    expect(
      screen.getAllByText("Available in Version 2").length,
    ).toBeGreaterThan(0);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
