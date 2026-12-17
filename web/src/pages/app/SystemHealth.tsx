import { useSystemStats, useTimeseries } from "@/api/hooks/useAnalytics";
import { LineChartCard } from "@/components/charts/ChartCards";
import { KpiTile } from "@/components/data/KpiTile";
import { Banner } from "@/components/feedback/Banner";
import { PageHeader } from "@/components/layout/PageHeader";
import { ms } from "@/lib/format";

export function SystemHealth() {
  const stats = useSystemStats();
  const timeseries = useTimeseries("1h");

  const throughputData =
    timeseries.data?.points.map((_, idx) => ({
      time: `-${(12 - idx) * 5}m`,
      events_per_sec: Number(
        (
          (stats.data?.events_per_sec ?? 140) *
          (0.9 + (idx % 4) * 0.05)
        ).toFixed(1),
      ),
    })) ?? [];

  const latencyData =
    timeseries.data?.points.map((p, idx) => ({
      time: `-${(12 - idx) * 5}m`,
      p95_latency_ms: p.p95_latency_ms || stats.data?.p95_latency_ms || 130,
    })) ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health"
        description="Pipeline health and scorer metrics."
      />

      <Banner variant="info" className="rounded-lg border">
        These values are illustrative demo data, not measured performance.
      </Banner>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-5">
        <KpiTile
          label="Throughput"
          value={stats.data ? `${stats.data.events_per_sec.toFixed(1)}/s` : "—"}
          loading={stats.isLoading}
        />
        <KpiTile
          label="p95 latency"
          value={stats.data ? ms(stats.data.p95_latency_ms) : "—"}
          loading={stats.isLoading}
        />
        <KpiTile
          label="Consumer lag"
          value={stats.data ? stats.data.consumer_lag : "—"}
          loading={stats.isLoading}
        />
        <KpiTile
          label="Scorer replicas"
          value={stats.data ? stats.data.scorer_replicas : "—"}
          loading={stats.isLoading}
        />
        <KpiTile
          label="Model version"
          value={stats.data ? stats.data.model_version : "—"}
          loading={stats.isLoading}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <LineChartCard
          title="Throughput over time (events/s)"
          data={throughputData}
          xKey="time"
          series={[
            {
              key: "events_per_sec",
              label: "Events/s",
              colorVar: "var(--blue-600)",
              fill: true,
            },
          ]}
          loading={timeseries.isLoading || stats.isLoading}
        />
        <LineChartCard
          title="p95 latency over time (ms)"
          data={latencyData}
          xKey="time"
          series={[
            {
              key: "p95_latency_ms",
              label: "p95 latency (ms)",
              colorVar: "var(--sky-600)",
            },
          ]}
          loading={timeseries.isLoading || stats.isLoading}
        />
      </div>
    </div>
  );
}
