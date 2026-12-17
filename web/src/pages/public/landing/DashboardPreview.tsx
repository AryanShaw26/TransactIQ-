import { DecisionBadge } from "@/components/data/DecisionBadge";
import { KpiTile } from "@/components/data/KpiTile";
import { RiskBar } from "@/components/data/RiskBar";
import { DemoPill } from "@/components/feedback/DemoPill";

const SAMPLE_ROWS = [
  {
    id: "TXN-8941",
    emp: "E-0042",
    vendor: "V-0102",
    amount: "₹9,850.00",
    decision: "BLOCK" as const,
    score: 0.89,
  },
  {
    id: "TXN-8940",
    emp: "E-0118",
    vendor: "V-0019",
    amount: "₹42,500.00",
    decision: "REVIEW" as const,
    score: 0.64,
  },
  {
    id: "TXN-8939",
    emp: "E-0007",
    vendor: "V-0044",
    amount: "₹2,140.00",
    decision: "APPROVE" as const,
    score: 0.12,
  },
];

export function DashboardPreview() {
  return (
    <div
      aria-label="Product dashboard preview running on demo data"
      className="rounded-lg border border-border bg-canvas p-4 shadow-popover"
    >
      <div className="mb-3 flex items-center justify-between">
        <span className="text-xs font-semibold text-ink">
          TransactIQ · Dashboard preview
        </span>
        <DemoPill />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <KpiTile label="Events / s" value="142.5" footer="Illustrative demo" />
        <KpiTile label="Flagged" value="2.18%" footer="9 of 412 events" />
      </div>
      <div className="mt-3 rounded border border-border bg-surface p-3">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-xs font-semibold text-ink">
            Latest decisions
          </span>
          <DemoPill />
        </div>
        <div className="space-y-2">
          {SAMPLE_ROWS.map((r) => (
            <div
              key={r.id}
              className="flex items-center justify-between gap-2 border-t border-border pt-2 text-xs"
            >
              <div className="min-w-0">
                <p className="mono font-medium text-ink">
                  {r.emp} · {r.vendor}
                </p>
                <p className="text-text-muted tabular-nums">{r.amount}</p>
              </div>
              <div className="flex items-center gap-2">
                <div className="hidden sm:block">
                  <RiskBar score={r.score} />
                </div>
                <DecisionBadge decision={r.decision} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
