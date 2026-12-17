export const money = (v: string | number, currency = "INR") =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency }).format(
    Number(v),
  );

export const dateTime = (iso: string, timeZone = "Asia/Kolkata") =>
  new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone,
  }).format(new Date(iso));

export const pct = (n: number) => `${n.toFixed(2)}%`;

export const ms = (n: number) => `${Math.round(n)} ms`;

export const riskScore = (n: number) => n.toFixed(2);
