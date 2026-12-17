import { useState } from "react";

import {
  useAlerts,
  type AlertOut,
  type AlertStatus,
  type Severity,
} from "@/api/hooks/useAlerts";
import { useCompanySettings } from "@/api/hooks/useCompany";
import { DataTable, type Column } from "@/components/data/DataTable";
import {
  DecisionBadge,
  SeverityBadge,
  StatusBadge,
} from "@/components/data/DecisionBadge";
import { Drawer } from "@/components/data/Drawer";
import { ReasonList, type ReasonItem } from "@/components/data/ReasonList";
import { RiskBar } from "@/components/data/RiskBar";
import { Tabs } from "@/components/data/Tabs";
import { DemoPill } from "@/components/feedback/DemoPill";
import { PageHeader } from "@/components/layout/PageHeader";
import { Select } from "@/components/ui/Select";
import { dateTime, money } from "@/lib/format";

export function Alerts() {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [selected, setSelected] = useState<AlertOut | null>(null);
  const [returnEl, setReturnEl] = useState<HTMLElement | null>(null);

  const settings = useCompanySettings();
  const tz = settings.data?.timezone ?? "Asia/Kolkata";

  const alerts = useAlerts({
    status: statusFilter === "all" ? undefined : (statusFilter as AlertStatus),
    severity:
      severityFilter === "all" ? undefined : (severityFilter as Severity),
  });

  const rows = alerts.data?.pages.flatMap((p) => p.items) ?? [];

  const columns: Column<AlertOut>[] = [
    {
      key: "created",
      header: "Created",
      render: (r) => (
        <span className="text-text-secondary">
          {dateTime(r.created_at, tz)}
        </span>
      ),
    },
    {
      key: "severity",
      header: "Severity",
      render: (r) => <SeverityBadge severity={r.severity} />,
    },
    {
      key: "status",
      header: "Status",
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: "emp",
      header: "Employee",
      render: (r) => (
        <span className="mono text-xs">{r.transaction.employee_id}</span>
      ),
    },
    {
      key: "vendor",
      header: "Vendor",
      render: (r) => (
        <span className="mono text-xs">{r.transaction.vendor_id}</span>
      ),
    },
    {
      key: "amount",
      header: "Amount",
      align: "right",
      render: (r) => money(r.transaction.amount, r.transaction.currency),
    },
    {
      key: "risk",
      header: "Risk",
      render: (r) => <RiskBar score={r.transaction.risk_score} />,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alerts"
        description="Flagged transactions requiring or having completed review."
        actions={<DemoPill />}
      />

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface p-4">
        <Select
          ariaLabel="Filter by status"
          value={statusFilter}
          onValueChange={setStatusFilter}
          options={[
            { value: "all", label: "All statuses" },
            { value: "OPEN", label: "Open" },
            { value: "CONFIRMED_FRAUD", label: "Confirmed fraud" },
            { value: "FALSE_POSITIVE", label: "False positive" },
          ]}
          className="w-48"
        />
        <Select
          ariaLabel="Filter by severity"
          value={severityFilter}
          onValueChange={setSeverityFilter}
          options={[
            { value: "all", label: "All severities" },
            { value: "MEDIUM", label: "Medium" },
            { value: "HIGH", label: "High" },
          ]}
          className="w-44"
        />
      </div>

      <DataTable
        rows={rows}
        columns={columns}
        rowKey={(r) => r.alert_id}
        selectedKey={selected?.alert_id}
        onRowClick={(r, el) => {
          setReturnEl(el);
          setSelected(r);
        }}
        loading={alerts.isLoading}
        error={alerts.error ? { message: alerts.error.message } : null}
        onRetry={() => alerts.refetch()}
        hasMore={alerts.hasNextPage}
        loadingMore={alerts.isFetchingNextPage}
        onLoadMore={() => alerts.fetchNextPage()}
      />

      <Drawer
        open={selected !== null}
        onOpenChange={(o) => !o && setSelected(null)}
        title={selected ? `Alert #${selected.alert_id}` : "Alert"}
        subtitle={
          selected
            ? `${selected.transaction.employee_id} · ${selected.transaction.vendor_id}`
            : undefined
        }
        returnFocusTo={returnEl}
      >
        {selected && (
          <Tabs
            items={[
              {
                value: "overview",
                label: "Overview",
                content: (
                  <div className="space-y-5">
                    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                      <dt className="text-text-muted">Status</dt>
                      <dd>
                        <StatusBadge status={selected.status} />
                      </dd>
                      <dt className="text-text-muted">Severity</dt>
                      <dd>
                        <SeverityBadge severity={selected.severity} />
                      </dd>
                      <dt className="text-text-muted">Decision</dt>
                      <dd>
                        <DecisionBadge
                          decision={selected.transaction.decision}
                        />
                      </dd>
                      <dt className="text-text-muted">Amount</dt>
                      <dd className="font-semibold tabular-nums">
                        {money(
                          selected.transaction.amount,
                          selected.transaction.currency,
                        )}
                      </dd>
                      <dt className="text-text-muted">Risk score</dt>
                      <dd>
                        <RiskBar score={selected.transaction.risk_score} />
                      </dd>
                      <dt className="text-text-muted">Created at</dt>
                      <dd>{dateTime(selected.created_at, tz)}</dd>
                    </dl>
                    <div className="rounded border border-border bg-blue-50/50 p-4 text-sm">
                      <h4 className="font-semibold text-ink">Review</h4>
                      <p className="mt-1 text-text-secondary">
                        {selected.reviewer
                          ? `Reviewed by ${selected.reviewer.name}`
                          : "Not yet reviewed."}
                      </p>
                      {selected.note && (
                        <p className="mt-2 text-ink">Note: {selected.note}</p>
                      )}
                    </div>
                  </div>
                ),
              },
              {
                value: "reasons",
                label: "Reasons",
                content: (
                  <ReasonList
                    reasons={selected.transaction.reasons as ReasonItem[]}
                  />
                ),
              },
            ]}
          />
        )}
      </Drawer>
    </div>
  );
}
