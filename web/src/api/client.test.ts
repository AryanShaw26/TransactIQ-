import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

describe("typed API client session handling", () => {
  beforeEach(() => {
    vi.resetModules();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("shares one refresh across concurrent 401s and keeps tokens out of storage", async () => {
    let refreshCalls = 0;
    const user = {
      user_id: "00000000-0000-4000-8000-000000000001",
      name: "Asha Rao",
      email: "asha@example.test",
      role: "org_admin",
      email_verified: true,
      department_id: null,
      company: { company_id: "acme-demo", name: "Acme Demo" },
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input);
      const path = new URL(request.url).pathname;

      if (path === "/v1/auth/refresh") {
        refreshCalls += 1;
        return Response.json({
          access_token: "fresh-token",
          token_type: "bearer",
          expires_in: 900,
        });
      }

      if (request.headers.get("Authorization") !== "Bearer fresh-token") {
        return Response.json(
          { error: { code: "unauthorized", message: "Unauthorized." } },
          { status: 401 },
        );
      }

      return Response.json(user);
    });
    vi.stubGlobal("fetch", fetchMock);
    const storageSpy = vi.spyOn(Storage.prototype, "setItem");
    const client = await import("@/api/client");
    client.setAccessToken("expired-token");

    const [first, second] = await Promise.all([
      client.api.GET("/v1/auth/me"),
      client.api.GET("/v1/auth/me"),
    ]);

    expect(first.data?.user_id).toBe(user.user_id);
    expect(second.data?.user_id).toBe(user.user_id);
    expect(refreshCalls).toBe(1);
    expect(storageSpy).not.toHaveBeenCalled();
  });

  it("ends the session after one failed retry without refreshing in a loop", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input);
      if (new URL(request.url).pathname === "/v1/auth/refresh") {
        return Response.json({
          access_token: "fresh-token",
          token_type: "bearer",
          expires_in: 900,
        });
      }
      return Response.json(
        { error: { code: "unauthorized", message: "Unauthorized." } },
        { status: 401 },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const client = await import("@/api/client");
    const onExpired = vi.fn();
    client.setAccessToken("expired-token");
    client.setSessionExpiredHandler(onExpired);

    await client.api.GET("/v1/auth/me");

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(onExpired).toHaveBeenCalledOnce();
    expect(client.getAccessToken()).toBeNull();
  });
});
