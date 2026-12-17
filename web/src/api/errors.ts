export interface ApiErrorDetail {
  field?: string;
  reason?: string;
  message?: string;
}

export class ApiError extends Error {
  code: string;
  details: ApiErrorDetail[];
  requestId: string | null;

  constructor(
    code: string,
    message: string,
    details: ApiErrorDetail[] = [],
    requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export function normalizeApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;
  if (err && typeof err === "object" && "error" in err) {
    const e = (
      err as {
        error: {
          code?: string;
          message?: string;
          details?: ApiErrorDetail[];
          request_id?: string | null;
        };
      }
    ).error;
    return new ApiError(
      e.code ?? "unknown",
      e.message ?? "Request failed.",
      e.details ?? [],
      e.request_id ?? null,
    );
  }
  return new ApiError(
    "network_error",
    err instanceof Error ? err.message : "Network error.",
  );
}

export function mapFieldErrors(err: ApiError): Record<string, string> {
  const out: Record<string, string> = {};
  for (const d of err.details) {
    if (d.field && d.message && !out[d.field]) {
      out[d.field] = d.message;
    }
  }
  return out;
}
