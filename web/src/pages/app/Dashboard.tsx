import { useState } from "react";
import { Link } from "react-router-dom";

import { useAlerts } from "@/api/hooks/useAlerts";
import {
  useSummary,
  useSystemStats,
  useTimeseries,
  type Window,
} from "@/api/hooks/useAnalytics";
import { useCompanySettings } from "@/api/hooks/useCompany";
import { DonutChartCard, LineChartCard } from "@/components/charts/ChartCards";
import { DataTable, type Column } from "@/components/data/DataTable";
import { SeverityBadge, StatusBadge } from "@/components/data/DecisionBadge";
import { KpiTile } from "@/components/data/KpiTile";
import { RiskBar } from "@/components/data/RiskBar";
import { PageHeader } from "@/components/layout/PageHeader";
import { Select } from "@/components/ui/Select";
import { dateTime, money, ms, pct } from "@/lib/format";

export function Dashboard() {
  const [windowVal, setWindowVal] = useState<Window>("24h");
  const summary = useSummary(windowVal);
  const timeseries = useTimeseries(windowVal);
  const stats = useSystemStats();
  const alerts = useAlerts({});
  const settings = useCompanySettings();

  const tz = settings.data?.timezone ?? "Asia/Kolkata";
  const latestAlerts = alerts.data?.pages[0]?.items.slice(0, 5) ?? [];

  const tsData =
    timeseries.data?.points.map((p) => ({
      time: new Date(p.t).toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
        timeZone: tz,
      }),
      events: p.events,
      flagged: p.flagged,
    })) ?? [];

  const mix = summary.data?.decision_mix;
  const mixSlices = mix
    ? [
        {
          name: "APPROVE",
          value: mix.APPROVE,
          colorVar: "var(--approve-solid)",
        },
        { name: "REVIEW", value: mix.REVIEW, colorVar: "var(--review-solid)" },
        { name: "BLOCK", value: mix.BLOCK, colorVar: "var(--block-solid)" },
      ]
    : [];

  type AlertRow = (typeof latestAlerts)[number];
  const columns: Column<AlertRow>[] = [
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
        title="Dashboard"
        description="Overview of spend decisions and open review alerts."
      />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
        <KpiTile
          label="Events / s"
          value={
            stats.data?.events_per_sec !== null && stats.data?.events_per_sec !== undefined
              ? stats.data.events_per_sec.toFixed(1)
              : stats.data
                ? "Unavailable"
                : "—"
          }
          footer="Throughput"
          loading={stats.isLoading}
          showDemoPill={false}
        />
        <KpiTile
          label="Flagged"
          value={summary.data ? pct(summary.data.flagged_pct) : "—"}
          footer={
            summary.data
              ? `${summary.data.flagged} of ${summary.data.events} events`
              : undefined
          }
          loading={summary.isLoading}
          showDemoPill={false}
        />
        <KpiTile
          label="p95 latency"
          value={summary.data ? ms(summary.data.p95_latency_ms) : "—"}
          footer="Scoring latency in the selected window"
          loading={summary.isLoading}
          showDemoPill={false}
        />
        <KpiTile
          label="Open alerts"
          value={summary.data ? summary.data.open_alerts : "—"}
          footer="Awaiting review"
          loading={summary.isLoading}
          showDemoPill={false}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <LineChartCard
            title="Events and flagged over time"
            data={tsData}
            xKey="time"
            series={[
              {
                key: "events",
                label: "Events",
                colorVar: "var(--blue-600)",
                fill: true,
              },
              {
                key: "flagged",
                label: "Flagged",
                colorVar: "var(--block-solid)",
              },
            ]}
            loading={timeseries.isLoading}
            showDemoPill={false}
            error={
              timeseries.error ? { message: timeseries.error.message } : null
            }
            onRetry={() => timeseries.refetch()}
            action={
              <Select
                ariaLabel="Time window"
                value={windowVal}
                onValueChange={(v) => setWindowVal(v as Window)}
                options={[
                  { value: "1h", label: "Last 1h" },
                  { value: "24h", label: "Last 24h" },
                  { value: "7d", label: "Last 7d" },
                ]}
              />
            }
          />
        </div>
        <DonutChartCard
          title="Decision mix"
          slices={mixSlices}
          total={summary.data?.events ?? 0}
          loading={summary.isLoading}
          showDemoPill={false}
          error={summary.error ? { message: summary.error.message } : null}
          onRetry={() => summary.refetch()}
        />
      </div>

      <div className="rounded-lg border border-border bg-surface p-4">
        <div className="mb-4 flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Latest alerts</h2>
          <Link
            to="/app/alerts"
            className="text-sm font-medium text-blue-700 hover:underline"
          >
            View all alerts →
          </Link>
        </div>
        <DataTable
          rows={latestAlerts}
          columns={columns}
          rowKey={(r) => r.alert_id}
          loading={alerts.isLoading}
          error={alerts.error ? { message: alerts.error.message } : null}
          onRetry={() => alerts.refetch()}
          emptyTitle="No alerts"
          emptyDescription="No alerts recorded."
        />
      </div>
    </div>
  );
}
