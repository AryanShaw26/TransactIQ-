import { describe, expect, it } from "vitest";

import { safeNext } from "@/auth/safeNext";

describe("safeNext", () => {
  it("allows internal app and platform destinations", () => {
    expect(safeNext("/app/transactions?decision=REVIEW")).toBe(
      "/app/transactions?decision=REVIEW",
    );
    expect(safeNext("/platform")).toBe("/platform");
  });

  it.each([
    "//evil.example",
    "https://evil.example",
    "/\\evil.example",
    "javascript:alert(1)",
    "/profile",
  ])("falls back for unsafe or unapproved destinations: %s", (destination) => {
    expect(safeNext(destination)).toBe("/app");
  });
});
