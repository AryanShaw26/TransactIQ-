const ALLOWED = ["/app", "/platform"];

export function safeNext(raw: string | null, fallback = "/app"): string {
  if (
    !raw ||
    !raw.startsWith("/") ||
    raw.startsWith("//") ||
    raw.includes("\\")
  ) {
    return fallback;
  }
  return ALLOWED.some(
    (p) => raw === p || raw.startsWith(`${p}/`) || raw.startsWith(`${p}?`),
  )
    ? raw
    : fallback;
}
