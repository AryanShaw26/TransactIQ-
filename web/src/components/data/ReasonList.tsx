const RULE_TITLES: Record<string, string> = {
  R1_duplicate_invoice: "This vendor and invoice number were already paid in the last 30 days.",
  R2_split_purchase: "Several payments to one vendor just under the approval limit in an hour.",
  R3_velocity_burst: "Unusually many transactions by one employee in ten minutes.",
  R4_amount_outlier: "Amount is far above this employee's normal spend.",
  R5_impossible_travel: "Card used in a different country within two hours.",
  R6_new_vendor_big_amount: "First payment to this vendor and the amount is unusually large.",
  R7_off_hours: "Spend at night or at a weekend in a category that is normally weekday.",
  R8_round_amounts: "Repeated round-number payments in 24 hours.",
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
