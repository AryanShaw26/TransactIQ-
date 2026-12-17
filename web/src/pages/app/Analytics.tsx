import { useState } from "react";

import {
  useByCategory,
  useTimeseries,
  useTopRisk,
  type Window,
} from "@/api/hooks/useAnalytics";
import { useCompanySettings } from "@/api/hooks/useCompany";
import { BarChartCard, LineChartCard } from "@/components/charts/ChartCards";
import { DataTable, type Column } from "@/components/data/DataTable";
import { RiskBar } from "@/components/data/RiskBar";
import { DemoPill } from "@/components/feedback/DemoPill";
import { RoadmapBadge } from "@/components/feedback/RoadmapBadge";
import { PageHeader } from "@/components/layout/PageHeader";
import { Select } from "@/components/ui/Select";
import { money } from "@/lib/format";

export function Analytics() {
  const [windowVal, setWindowVal] = useState<Window>("7d");
  const settings = useCompanySettings();
  const tz = settings.data?.timezone ?? "Asia/Kolkata";

  const byCategory = useByCategory(windowVal);
  const timeseries = useTimeseries(windowVal);
  const topEmployees = useTopRisk("employee", windowVal);
  const topVendors = useTopRisk("vendor", windowVal);

  const catData =
    byCategory.data?.items.map((i) => ({
      category: i.category.replace("_", " "),
      flagged_spend: Number(i.flagged_spend),
    })) ?? [];

  const tsData =
    timeseries.data?.points.map((p) => ({
      time: new Date(p.t).toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        timeZone: tz,
      }),
      events: p.events,
      flagged: p.flagged,
    })) ?? [];

  type RiskRow = NonNullable<typeof topEmployees.data>["items"][number];
  const riskCols: Column<RiskRow>[] = [
    {
      key: "id",
      header: "ID",
      render: (r) => <span className="mono text-xs font-medium">{r.id}</span>,
    },
    {
      key: "count",
      header: "Flagged",
      align: "right",
      render: (r) => r.flagged_count,
    },
    {
      key: "spend",
      header: "Flagged spend",
      align: "right",
      render: (r) => money(r.flagged_spend),
    },
    {
      key: "max",
      header: "Max risk",
      render: (r) => <RiskBar score={r.max_risk_score} />,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        description="Spend breakdown and entity risk across the selected window."
        actions={
          <Select
            ariaLabel="Analytics time window"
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <BarChartCard
          title="Flagged spend by category"
          data={catData}
          xKey="category"
          yKey="flagged_spend"
          yLabel="Flagged spend (INR)"
          loading={byCategory.isLoading}
          error={
            byCategory.error ? { message: byCategory.error.message } : null
          }
          onRetry={() => byCategory.refetch()}
        />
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
          error={
            timeseries.error ? { message: timeseries.error.message } : null
          }
          onRetry={() => timeseries.refetch()}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-ink">
              Top-risk employees
            </h2>
            <DemoPill />
          </div>
          <DataTable
            rows={topEmployees.data?.items ?? []}
            columns={riskCols}
            rowKey={(r) => r.id}
            loading={topEmployees.isLoading}
            error={
              topEmployees.error
                ? { message: topEmployees.error.message }
                : null
            }
            onRetry={() => topEmployees.refetch()}
          />
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-ink">
              Top-risk vendors
            </h2>
            <DemoPill />
          </div>
          <DataTable
            rows={topVendors.data?.items ?? []}
            columns={riskCols}
            rowKey={(r) => r.id}
            loading={topVendors.isLoading}
            error={
              topVendors.error ? { message: topVendors.error.message } : null
            }
            onRetry={() => topVendors.refetch()}
          />
        </div>
      </div>

      <div className="rounded-lg border border-border bg-surface p-6">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">
            Hourly spend heatmap
          </h2>
          <RoadmapBadge label="Roadmap · Version 3" />
        </div>
        <p className="mt-1 text-sm text-text-muted">
          Hour-of-day by weekday flagged distribution arrives with ClickHouse
          analytics in Version 3.
        </p>
      </div>
    </div>
  );
}
