import type { ReactNode } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { DemoPill } from "@/components/feedback/DemoPill";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Skeleton } from "@/components/feedback/Skeleton";

function ChartCardShell({
  title,
  action,
  showDemoPill = true,
  loading,
  error,
  onRetry,
  empty,
  srSummary,
  children,
}: {
  title: string;
  action?: ReactNode;
  showDemoPill?: boolean;
  loading?: boolean;
  error?: { message: string; requestId?: string | null } | null;
  onRetry?: () => void;
  empty?: boolean;
  srSummary?: string;
  children: ReactNode;
}) {
  return (
    <div
      className="rounded-lg border border-border bg-surface p-4"
      aria-busy={loading || undefined}
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <h3 className="text-base font-semibold text-ink">{title}</h3>
          {showDemoPill && <DemoPill />}
        </div>
        {action}
      </div>
      {srSummary && <p className="sr-only">{srSummary}</p>}
      {loading ? (
        <Skeleton className="h-60 w-full" />
      ) : error ? (
        <ErrorState
          message={error.message}
          requestId={error.requestId}
          onRetry={onRetry}
        />
      ) : empty ? (
        <EmptyState
          title="No chart data"
          description="No events recorded for this time window."
        />
      ) : (
        children
      )}
    </div>
  );
}

export function LineChartCard<T extends Record<string, unknown>>({
  title,
  data,
  xKey,
  series,
  action,
  showDemoPill = true,
  loading,
  error,
  onRetry,
  srSummary,
}: {
  title: string;
  data: T[];
  xKey: string;
  series: { key: string; label: string; colorVar: string; fill?: boolean }[];
  action?: ReactNode;
  showDemoPill?: boolean;
  loading?: boolean;
  error?: { message: string; requestId?: string | null } | null;
  onRetry?: () => void;
  srSummary?: string;
}) {
  return (
    <ChartCardShell
      title={title}
      action={action}
      showDemoPill={showDemoPill}
      loading={loading}
      error={error}
      onRetry={onRetry}
      empty={data.length === 0}
      srSummary={srSummary}
    >
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
          >
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey={xKey}
              tick={{ fontSize: 12, fill: "var(--text-muted)" }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fontSize: 12, fill: "var(--text-muted)" }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: "var(--radius)",
                boxShadow: "var(--shadow-popover)",
                fontSize: "12px",
              }}
            />
            {series.map((s) => (
              <Area
                key={s.key}
                type="monotone"
                dataKey={s.key}
                name={s.label}
                stroke={s.colorVar}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
                fill={s.fill ? "var(--blue-100)" : "transparent"}
                fillOpacity={s.fill ? 0.6 : 0}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </ChartCardShell>
  );
}

export function BarChartCard<T extends Record<string, unknown>>({
  title,
  data,
  xKey,
  yKey,
  yLabel,
  action,
  showDemoPill = true,
  loading,
  error,
  onRetry,
  srSummary,
}: {
  title: string;
  data: T[];
  xKey: string;
  yKey: string;
  yLabel: string;
  action?: ReactNode;
  showDemoPill?: boolean;
  loading?: boolean;
  error?: { message: string; requestId?: string | null } | null;
  onRetry?: () => void;
  srSummary?: string;
}) {
  return (
    <ChartCardShell
      title={title}
      action={action}
      showDemoPill={showDemoPill}
      loading={loading}
      error={error}
      onRetry={onRetry}
      empty={data.length === 0}
      srSummary={srSummary}
    >
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
            barCategoryGap={8}
          >
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey={xKey}
              tick={{ fontSize: 12, fill: "var(--text-muted)" }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fontSize: 12, fill: "var(--text-muted)" }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: "var(--radius)",
                boxShadow: "var(--shadow-popover)",
                fontSize: "12px",
              }}
            />
            <Bar
              dataKey={yKey}
              name={yLabel}
              fill="var(--blue-600)"
              radius={[6, 6, 0, 0]}
              maxBarSize={24}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCardShell>
  );
}

export interface DonutSlice {
  name: string;
  value: number;
  colorVar: string;
}

export function DonutChartCard({
  title,
  slices,
  total,
  showDemoPill = true,
  loading,
  error,
  onRetry,
  srSummary,
}: {
  title: string;
  slices: DonutSlice[];
  total: number;
  showDemoPill?: boolean;
  loading?: boolean;
  error?: { message: string; requestId?: string | null } | null;
  onRetry?: () => void;
  srSummary?: string;
}) {
  return (
    <ChartCardShell
      title={title}
      showDemoPill={showDemoPill}
      loading={loading}
      error={error}
      onRetry={onRetry}
      empty={total === 0}
      srSummary={srSummary}
    >
      <div className="flex flex-col items-center gap-4">
        <div className="relative h-48 w-48">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={slices}
                dataKey="value"
                nameKey="name"
                innerRadius={56}
                outerRadius={74}
                paddingAngle={2}
                stroke="none"
              >
                {slices.map((s) => (
                  <Cell key={s.name} fill={s.colorVar} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  backgroundColor: "var(--surface)",
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius)",
                  boxShadow: "var(--shadow-popover)",
                  fontSize: "12px",
                }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-2xl font-bold text-ink tabular-nums">
              {total}
            </span>
            <span className="text-xs text-text-muted">Total</span>
          </div>
        </div>
        <ul className="w-full space-y-1.5 text-sm">
          {slices.map((s) => {
            const pctVal =
              total > 0 ? ((s.value / total) * 100).toFixed(1) : "0.0";
            return (
              <li key={s.name} className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-text-secondary">
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: s.colorVar }}
                    aria-hidden="true"
                  />
                  <span>{s.name}</span>
                </span>
                <span className="font-medium text-ink tabular-nums">
                  {s.value} ({pctVal}%)
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </ChartCardShell>
  );
}
