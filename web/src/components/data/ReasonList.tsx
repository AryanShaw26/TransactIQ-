const RULE_TITLES: Record<string, string> = {
  R1_duplicate_invoice: "Duplicate invoice",
  R2_split_purchase: "Split purchase near the approval limit",
  R3_velocity_burst: "Unusual burst of transactions",
  R4_amount_outlier: "Amount far above normal",
  R5_impossible_travel: "Impossible travel",
  R6_new_vendor_big_amount: "New vendor with a large amount",
  R7_off_hours: "Off-hours spend",
  R8_round_amounts: "Repeated round amounts",
};

export type ReasonItem =
  | { type: "rule"; code: string; detail: string; weight: number }
  | { type: "model"; feature: string; contribution: number }
  | { type: "receipt"; code: string; detail: string };

export function ReasonList({ reasons }: { reasons: ReasonItem[] }) {
  if (!reasons || reasons.length === 0) {
    return (
      <div className="rounded border border-border bg-blue-50/50 p-4 text-sm text-text-secondary">
        No reasons — approved automatically
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {reasons.map((r, idx) => {
        if (r.type === "rule") {
          const title = RULE_TITLES[r.code] ?? r.code;
          return (
            <div
              key={idx}
              className="rounded border border-border bg-surface p-3.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="text-sm font-semibold text-ink">{title}</h4>
                  <p className="mono text-xs text-text-muted">{r.code}</p>
                </div>
                <span className="mono rounded-sm bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">
                  weight {r.weight.toFixed(2)}
                </span>
              </div>
              <p className="mt-2 text-sm text-text-secondary">{r.detail}</p>
            </div>
          );
        }

        if (r.type === "model") {
          const pctWidth = Math.min(
            100,
            Math.max(8, Math.round(r.contribution * 100)),
          );
          return (
            <div
              key={idx}
              className="rounded border border-border bg-surface p-3.5"
            >
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium text-ink">
                  Model factor:{" "}
                  <code className="mono text-xs">{r.feature}</code>
                </span>
                <span className="mono text-xs font-medium text-blue-700">
                  +{r.contribution.toFixed(2)}
                </span>
              </div>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-blue-100">
                <div
                  className="h-full rounded-full bg-blue-600"
                  style={{ width: `${pctWidth}%` }}
                />
              </div>
            </div>
          );
        }

        return (
          <div
            key={idx}
            className="rounded border border-border bg-surface p-3.5"
          >
            <p className="mono text-xs font-medium text-ink">{r.code}</p>
            <p className="mt-1 text-sm text-text-secondary">{r.detail}</p>
          </div>
        );
      })}
    </div>
  );
}
