import createClient from "openapi-fetch";
import type { paths } from "./schema";

const baseUrl =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ||
  "http://localhost:8001";

let accessToken: string | null = null;
let sessionExpiredHandler: (() => void) | null = null;
let refreshInFlight: Promise<string | null> | null = null;

export type DataSource = "demo" | "live" | null;
let dataSource: DataSource = null;
const dsListeners = new Set<(d: DataSource) => void>();

export const setAccessToken = (t: string | null) => {
  accessToken = t;
};

export const getAccessToken = () => accessToken;

export const setSessionExpiredHandler = (fn: (() => void) | null) => {
  sessionExpiredHandler = fn;
};

export const getDataSource = () => dataSource;

export const subscribeDataSource = (fn: (d: DataSource) => void) => {
  dsListeners.add(fn);
  return () => {
    dsListeners.delete(fn);
  };
};

const NO_REFRESH = new Set([
  "/v1/auth/login",
  "/v1/auth/register",
  "/v1/auth/refresh",
  "/v1/auth/forgot-password",
  "/v1/auth/reset-password",
  "/v1/auth/verify-email",
  "/v1/auth/logout",
]);

async function doRefresh(): Promise<string | null> {
  try {
    const res = await fetch(`${baseUrl}/v1/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { "X-Requested-With": "TransactIQ" },
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { access_token: string };
    accessToken = data.access_token;
    return accessToken;
  } catch {
    return null;
  }
}

/** One shared refresh for any number of concurrent 401s. */
export function refreshSession(): Promise<string | null> {
  if (!refreshInFlight) {
    refreshInFlight = doRefresh().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

function send(req: Request, token: string | null): Promise<Response> {
  const headers = new Headers(req.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (new URL(req.url).pathname.startsWith("/v1/auth/")) {
    headers.set("X-Requested-With", "TransactIQ");
  }
  return fetch(new Request(req, { headers, credentials: "include" }));
}

async function apiFetch(input: Request): Promise<Response> {
  const retryCopy = input.clone();
  let res = await send(input, accessToken);
  const path = new URL(input.url).pathname;
  if (res.status === 401 && !NO_REFRESH.has(path)) {
    const token = await refreshSession();
    if (token) res = await send(retryCopy, token);
    if (!token || res.status === 401) {
      accessToken = null;
      sessionExpiredHandler?.();
    }
  }
  const ds = res.headers.get("X-Data-Source");
  if (ds === "demo" || ds === "live") {
    dataSource = ds;
    dsListeners.forEach((l) => l(ds));
  }
  return res;
}

export const api = createClient<paths>({ baseUrl, fetch: apiFetch });
