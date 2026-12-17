import { cn } from "@/lib/cn";
import { riskScore } from "@/lib/format";

export function RiskBar({
  score,
  reviewThreshold = 0.45,
  blockThreshold = 0.8,
}: {
  score: number | null | undefined;
  reviewThreshold?: number;
  blockThreshold?: number;
}) {
  if (score === null || score === undefined)
    return <span className="text-xs text-text-muted">—</span>;

  const clamped = Math.max(0, Math.min(1, score));
  const fillCls =
    clamped >= blockThreshold
      ? "bg-block-solid"
      : clamped >= reviewThreshold
        ? "bg-review-solid"
        : "bg-approve-solid";

  return (
    <div className="inline-flex items-center gap-2">
      <div
        role="meter"
        aria-label="Risk score"
        aria-valuenow={clamped}
        aria-valuemin={0}
        aria-valuemax={1}
        className="h-1.5 w-16 overflow-hidden rounded-full bg-blue-100"
      >
        <div
          className={cn("h-full rounded-full", fillCls)}
          style={{ width: `${Math.round(clamped * 100)}%` }}
        />
      </div>
      <span className="mono text-xs font-medium text-ink">
        {riskScore(clamped)}
      </span>
    </div>
  );
}
