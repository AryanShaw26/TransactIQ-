import { DemoPill } from "@/components/feedback/DemoPill";
import { Skeleton } from "@/components/feedback/Skeleton";

export function KpiTile({
  label,
  value,
  footer,
  loading = false,
  showDemoPill = true,
}: {
  label: string;
  value: string | number;
  footer?: string;
  loading?: boolean;
  showDemoPill?: boolean;
}) {
  return (
    <div
      className="rounded border border-border bg-surface p-4"
      aria-busy={loading || undefined}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-text-muted">{label}</span>
        {showDemoPill && <DemoPill />}
      </div>
      {loading ? (
        <Skeleton className="mt-3 h-8 w-24" />
      ) : (
        <div className="mt-2 text-[32px] font-bold leading-tight tracking-tight text-ink tabular-nums">
          {value}
        </div>
      )}
      {footer && <p className="mt-1 text-xs text-text-muted">{footer}</p>}
    </div>
  );
}
