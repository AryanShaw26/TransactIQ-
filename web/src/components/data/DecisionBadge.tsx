import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  ShieldAlert,
  ShieldX,
} from "lucide-react";

import { cn } from "@/lib/cn";

export type Decision = "APPROVE" | "REVIEW" | "BLOCK";
export type Severity = "MEDIUM" | "HIGH";
export type AlertStatus = "OPEN" | "CONFIRMED_FRAUD" | "FALSE_POSITIVE";

export function DecisionBadge({
  decision,
}: {
  decision: Decision | null | undefined;
}) {
  if (!decision) return <span className="text-xs text-text-muted">—</span>;
  const cfg: Record<
    Decision,
    { label: string; cls: string; Icon: typeof CheckCircle2 }
  > = {
    APPROVE: {
      label: "APPROVE",
      cls: "bg-approve-bg text-approve-fg",
      Icon: CheckCircle2,
    },
    REVIEW: { label: "REVIEW", cls: "bg-review-bg text-review-fg", Icon: Eye },
    BLOCK: { label: "BLOCK", cls: "bg-block-bg text-block-fg", Icon: ShieldX },
  };
  const { label, cls, Icon } = cfg[decision];
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1 rounded-full px-2 text-xs font-semibold",
        cls,
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const isHigh = severity === "HIGH";
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1 rounded-full px-2 text-xs font-semibold",
        isHigh ? "bg-block-bg text-block-fg" : "bg-review-bg text-review-fg",
      )}
    >
      {isHigh ? (
        <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      ) : (
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      )}
      <span>{severity}</span>
    </span>
  );
}

export function StatusBadge({ status }: { status: AlertStatus }) {
  const cfg: Record<AlertStatus, { label: string; cls: string }> = {
    OPEN: { label: "Open", cls: "bg-blue-100 text-blue-700" },
    CONFIRMED_FRAUD: {
      label: "Confirmed fraud",
      cls: "bg-block-bg text-block-fg",
    },
    FALSE_POSITIVE: {
      label: "False positive",
      cls: "bg-disabled-bg text-text-secondary",
    },
  };
  const { label, cls } = cfg[status];
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center rounded-full px-2.5 text-xs font-semibold",
        cls,
      )}
    >
      {label}
    </span>
  );
}
