import { useState } from "react";

import {
  useAlerts,
  useReviewAlert,
  type AlertOut,
  type AlertStatus,
} from "@/api/hooks/useAlerts";
import { useCompanySettings } from "@/api/hooks/useCompany";
import { DecisionBadge, SeverityBadge } from "@/components/data/DecisionBadge";
import { Drawer } from "@/components/data/Drawer";
import { ReasonList, type ReasonItem } from "@/components/data/ReasonList";
import { RiskBar } from "@/components/data/RiskBar";
import { ConfirmDialog } from "@/components/feedback/ConfirmDialog";
import { DemoPill } from "@/components/feedback/DemoPill";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Skeleton } from "@/components/feedback/Skeleton";
import { useToast } from "@/components/feedback/Toast";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { dateTime, money } from "@/lib/format";

export function ReviewQueue() {
  const { push } = useToast();
  const settings = useCompanySettings();
  const tz = settings.data?.timezone ?? "Asia/Kolkata";

  const alerts = useAlerts({ status: "OPEN" });
  const reviewMutation = useReviewAlert();

  const items = alerts.data?.pages.flatMap((p) => p.items) ?? [];
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [note, setNote] = useState("");
  const [pendingAction, setPendingAction] = useState<AlertStatus | null>(null);

  const selected: AlertOut | null =
    items.find((a) => a.alert_id === selectedId) ?? items[0] ?? null;

  const submitDecision = async () => {
    if (!selected || !pendingAction) return;
    const action = pendingAction;
    const targetId = selected.alert_id;
    setPendingAction(null);
    try {
      await reviewMutation.mutateAsync({
        alertId: targetId,
        status: action,
        note: note.trim() || undefined,
      });
      setNote("");
      setMobileDrawerOpen(false);
      push(
        action === "CONFIRMED_FRAUD"
          ? "Marked as confirmed fraud (demo)"
          : "Marked as false positive (demo)",
        "success",
      );
    } catch (err) {
      push(
        err instanceof Error ? err.message : "Could not update alert.",
        "error",
      );
    }
  };

  const renderDetail = (item: AlertOut) => (
    <div className="flex h-full flex-col justify-between gap-4">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-ink">
              Alert #{item.alert_id}
            </h2>
            <p className="text-xs text-text-muted">
              {dateTime(item.created_at, tz)}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <DemoPill />
            <SeverityBadge severity={item.severity} />
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-3 rounded border border-border bg-blue-50/40 p-4 text-sm">
          <div>
            <dt className="text-xs text-text-muted">Amount</dt>
            <dd className="font-semibold text-ink tabular-nums">
              {money(item.transaction.amount, item.transaction.currency)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-text-muted">Decision</dt>
            <dd className="mt-0.5">
              <DecisionBadge decision={item.transaction.decision} />
            </dd>
          </div>
          <div>
            <dt className="text-xs text-text-muted">Employee</dt>
            <dd className="mono">{item.transaction.employee_id}</dd>
          </div>
          <div>
            <dt className="text-xs text-text-muted">Vendor</dt>
            <dd className="mono">{item.transaction.vendor_id}</dd>
          </div>
          <div className="col-span-2">
            <dt className="text-xs text-text-muted">Risk score</dt>
            <dd className="mt-1">
              <RiskBar score={item.transaction.risk_score} />
            </dd>
          </div>
        </dl>

        <div>
          <h3 className="mb-2.5 text-sm font-semibold text-ink">Reasons</h3>
          <ReasonList reasons={item.transaction.reasons as ReasonItem[]} />
        </div>
      </div>

      <div className="sticky bottom-0 border-t border-border bg-surface pt-4">
        <label
          htmlFor="review-note"
          className="block text-sm font-medium text-ink"
        >
          Review note{" "}
          <span className="text-xs font-normal text-text-muted">
            (optional)
          </span>
        </label>
        <textarea
          id="review-note"
          rows={3}
          maxLength={2000}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Add context for auditability…"
          className="mt-1.5 w-full rounded border border-border-input bg-surface p-3 text-sm text-ink placeholder:text-text-muted"
        />
        <div className="mt-1 flex justify-end text-xs text-text-muted">
          {note.length} / 2000
        </div>

        <div className="mt-3 flex flex-wrap gap-3">
          <Button
            variant="primary"
            onClick={() => setPendingAction("CONFIRMED_FRAUD")}
            disabled={reviewMutation.isPending}
          >
            Confirm fraud
          </Button>
          <Button
            variant="secondary"
            onClick={() => setPendingAction("FALSE_POSITIVE")}
            disabled={reviewMutation.isPending}
          >
            Mark false positive
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Review Queue"
        description="Review open alerts and record fraud or false-positive decisions (demo store)."
        actions={<DemoPill />}
      />

      {alerts.isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : alerts.error ? (
        <ErrorState
          message={alerts.error.message}
          onRetry={() => alerts.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="Queue is clear"
          description="All open alerts in this demo dataset have been reviewed."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-2.5 lg:col-span-5">
            {items.map((a) => {
              const active = selected?.alert_id === a.alert_id;
              return (
                <button
                  key={a.alert_id}
                  type="button"
                  onClick={() => {
                    setSelectedId(a.alert_id);
                    setMobileDrawerOpen(true);
                  }}
                  className={cn(
                    "w-full rounded-lg border bg-surface p-4 text-left transition-colors",
                    active
                      ? "border-blue-600 bg-blue-50/50"
                      : "border-border hover:bg-blue-50/30",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <SeverityBadge severity={a.severity} />
                    <span className="font-semibold text-ink tabular-nums">
                      {money(a.transaction.amount, a.transaction.currency)}
                    </span>
                  </div>
                  <div className="mt-2 flex items-center justify-between text-xs text-text-secondary">
                    <span className="mono">
                      {a.transaction.employee_id} · {a.transaction.vendor_id}
                    </span>
                    <span>{dateTime(a.created_at, tz)}</span>
                  </div>
                  <div className="mt-2">
                    <RiskBar score={a.transaction.risk_score} />
                  </div>
                </button>
              );
            })}
            {alerts.hasNextPage && (
              <Button
                variant="secondary"
                size="sm"
                loading={alerts.isFetchingNextPage}
                onClick={() => alerts.fetchNextPage()}
                className="w-full"
              >
                Load more
              </Button>
            )}
          </div>

          <div className="hidden rounded-lg border border-border bg-surface p-6 lg:col-span-7 lg:block">
            {selected && renderDetail(selected)}
          </div>
        </div>
      )}

      {/* Mobile/tablet detail drawer (< 1024px) */}
      <div className="lg:hidden">
        <Drawer
          open={mobileDrawerOpen && selected !== null}
          onOpenChange={setMobileDrawerOpen}
          title={selected ? `Alert #${selected.alert_id}` : "Alert"}
        >
          {selected && renderDetail(selected)}
        </Drawer>
      </div>

      <ConfirmDialog
        open={pendingAction !== null}
        onOpenChange={(o) => !o && setPendingAction(null)}
        title={
          pendingAction === "CONFIRMED_FRAUD"
            ? "Confirm fraud?"
            : "Mark as false positive?"
        }
        description={
          pendingAction === "CONFIRMED_FRAUD"
            ? "This will resolve the alert as Confirmed Fraud in the in-memory demo store."
            : "This will resolve the alert as False Positive in the in-memory demo store."
        }
        confirmLabel={
          pendingAction === "CONFIRMED_FRAUD"
            ? "Confirm fraud"
            : "Mark false positive"
        }
        onConfirm={submitDecision}
        loading={reviewMutation.isPending}
      />
    </div>
  );
}
