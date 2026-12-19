import { useEffect, useState } from "react";

import { getDataSource, subscribeDataSource, type DataSource } from "@/api/client";
import { useSystemStats, useTimeseries } from "@/api/hooks/useAnalytics";
import { LineChartCard } from "@/components/charts/ChartCards";
import { KpiTile } from "@/components/data/KpiTile";
import { Banner } from "@/components/feedback/Banner";
import { PageHeader } from "@/components/layout/PageHeader";
import { cn } from "@/lib/cn";
import { ms } from "@/lib/format";

export function SystemHealth() {
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [dataSource, setDataSource] = useState<DataSource>(() => getDataSource());

  useEffect(() => subscribeDataSource(setDataSource), []);

  const stats = useSystemStats({ refetchInterval: autoRefresh ? 3000 : false });
  const timeseries = useTimeseries("1h");

  const isDemo = dataSource === "demo";
  const d = stats.data;
  const hbAge = d?.heartbeat_age_s;
  const hbHealthy = hbAge !== null && hbAge !== undefined && hbAge < 10;

  const throughputData =
    timeseries.data?.points.map((p, idx) => ({
      time: `-${(12 - idx) * 5}m`,
      events_per_sec: p.events,
    })) ?? [];

  const latencyData =
    timeseries.data?.points.map((p, idx) => ({
      time: `-${(12 - idx) * 5}m`,
      p95_latency_ms: p.p95_latency_ms,
    })) ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health"
        description="Pipeline throughput, latency, consumer lag, scorer heartbeat, and active thresholds."
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {stats.dataUpdatedAt > 0 && (
              <span className="text-xs text-text-muted">
                Last refresh: {new Date(stats.dataUpdatedAt).toLocaleTimeString("en-IN")}
              </span>
            )}
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-text-secondary">
              <input
                type="checkbox"
                checked={autoRefresh}
                onChange={(e) => setAutoRefresh(e.target.checked)}
                className="h-4 w-4 rounded border-border-input accent-blue-600"
              />
              Auto-refresh (3s)
            </label>
          </div>
        }
      />

      {isDemo && (
        <Banner variant="info" className="rounded-lg border">
          These values are illustrative demo data, not measured performance.
        </Banner>
      )}

      {!isDemo && d && (!d.stats_available || !d.lag_available) && (
        <Banner variant="warning" className="rounded-lg border">
          Some live telemetry sources are currently unavailable. Missing metrics are shown as &quot;Unavailable&quot; rather than zero.
        </Banner>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-5">
        <KpiTile
          label="Throughput"
          value={d ? (d.events_per_sec !== null && d.events_per_sec !== undefined ? `${d.events_per_sec.toFixed(1)}/s` : "Unavailable") : "—"}
          loading={stats.isLoading}
          showDemoPill={isDemo}
        />
        <KpiTile
          label="p95 latency (5m)"
          value={d ? (d.p95_latency_ms !== null && d.p95_latency_ms !== undefined ? ms(d.p95_latency_ms) : "Unavailable") : "—"}
          loading={stats.isLoading}
          showDemoPill={isDemo}
        />
        <KpiTile
          label="Consumer lag"
          value={d ? (d.consumer_lag !== null && d.consumer_lag !== undefined ? d.consumer_lag : "Unavailable") : "—"}
          loading={stats.isLoading}
          showDemoPill={isDemo}
        />
        <KpiTile
          label="Scorer replicas"
          value={d ? (d.scorer_replicas !== null && d.scorer_replicas !== undefined ? d.scorer_replicas : "Unavailable") : "—"}
          loading={stats.isLoading}
          showDemoPill={isDemo}
        />
        <KpiTile
          label="Model version"
          value={d ? d.model_version : "—"}
          loading={stats.isLoading}
          showDemoPill={isDemo}
        />
      </div>

      {/* Heartbeat & Active Thresholds */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <div className="rounded-lg border border-border bg-surface p-5">
          <h2 className="text-base font-semibold text-ink">Scorer heartbeat</h2>
          <div className="mt-3 flex items-center gap-2.5">
            <span
              className={cn(
                "h-3 w-3 rounded-full",
                hbHealthy ? "bg-approve-solid" : "bg-block-solid",
              )}
              aria-hidden="true"
            />
            <span className="text-sm font-medium text-ink">
              {hbAge !== null && hbAge !== undefined
                ? `Heartbeat received ${Math.round(hbAge)} seconds ago`
                : "No recent scorer heartbeat"}
            </span>
          </div>
          <p className="mt-1 text-xs text-text-muted">Green when last heartbeat is under 10 seconds ago; red otherwise.</p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-5">
          <h2 className="text-base font-semibold text-ink">Active thresholds</h2>
          <dl className="mt-3 grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-xs text-text-muted">Review threshold</dt>
              <dd className="mono font-semibold text-ink">
                {d?.review_threshold !== null && d?.review_threshold !== undefined ? d.review_threshold.toFixed(2) : "Unavailable"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-text-muted">Block threshold</dt>
              <dd className="mono font-semibold text-ink">
                {d?.block_threshold !== null && d?.block_threshold !== undefined ? d.block_threshold.toFixed(2) : "Unavailable"}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <LineChartCard
          title="Recent events per bucket"
          data={throughputData}
          xKey="time"
          series={[{ key: "events_per_sec", label: "Events", colorVar: "var(--blue-600)", fill: true }]}
          loading={timeseries.isLoading}
          showDemoPill={isDemo}
        />
        <LineChartCard
          title="p95 latency over time (ms)"
          data={latencyData}
          xKey="time"
          series={[{ key: "p95_latency_ms", label: "p95 latency (ms)", colorVar: "var(--sky-600)" }]}
          loading={timeseries.isLoading}
          showDemoPill={isDemo}
        />
      </div>
    </div>
  );
}
