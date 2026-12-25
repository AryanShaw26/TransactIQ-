import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Copy } from "lucide-react";

import { useCompanySettings } from "@/api/hooks/useCompany";
import { useTransactions, type Decision } from "@/api/hooks/useTransactions";
import type { components } from "@/api/schema";
import { DataTable, type Column } from "@/components/data/DataTable";
import { DecisionBadge } from "@/components/data/DecisionBadge";
import { Drawer } from "@/components/data/Drawer";
import { ReasonList, type ReasonItem } from "@/components/data/ReasonList";
import { RiskBar } from "@/components/data/RiskBar";
import { Tabs } from "@/components/data/Tabs";
import { useToast } from "@/components/feedback/Toast";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { cn } from "@/lib/cn";
import { dateTime, money, ms } from "@/lib/format";

type TxnOut = components["schemas"]["TransactionOut"];

const DECISIONS: Decision[] = ["APPROVE", "REVIEW", "BLOCK"];
const CATEGORIES = [
  "",
  "travel",
  "meals",
  "software",
  "office",
  "vendor_invoice",
  "utilities",
  "training",
  "marketing",
];

export function Transactions() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { push } = useToast();
  const settings = useCompanySettings();
  const tz = settings.data?.timezone ?? "Asia/Kolkata";

  const selectedDecisions =
    (searchParams.get("decision")?.split(",").filter(Boolean) as Decision[]) ??
    [];
  const category = searchParams.get("category") ?? "";
  const search = searchParams.get("search") ?? "";
  const from = searchParams.get("from") ?? "";
  const to = searchParams.get("to") ?? "";

  const [selectedTxn, setSelectedTxn] = useState<TxnOut | null>(null);
  const [returnEl, setReturnEl] = useState<HTMLElement | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);

  const txns = useTransactions(
    {
      decision: selectedDecisions,
      category,
      search,
      from: from ? `${from}T00:00:00Z` : undefined,
      to: to ? `${to}T23:59:59Z` : undefined,
    },
    { refetchInterval: autoRefresh ? 3000 : false },
  );

  const rows = txns.data?.pages.flatMap((p) => p.items) ?? [];

  const updateParam = (key: string, val: string) => {
    const next = new URLSearchParams(searchParams);
    if (val) next.set(key, val);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const toggleDecision = (d: Decision) => {
    const nextSet = new Set(selectedDecisions);
    if (nextSet.has(d)) nextSet.delete(d);
    else nextSet.add(d);
    updateParam("decision", Array.from(nextSet).join(","));
  };

  const clearFilters = () => setSearchParams({}, { replace: true });

  const columns: Column<TxnOut>[] = [
    {
      key: "occurred",
      header: "Time",
      sortable: true,
      sortValue: (r) => r.occurred_at,
      render: (r) => (
        <span className="text-text-secondary">
          {dateTime(r.occurred_at, tz)}
        </span>
      ),
    },
    {
      key: "txn_id",
      header: "Txn ID",
      render: (r) => (
        <span className="mono text-xs text-text-muted" title={r.txn_id}>
          {r.txn_id.slice(0, 8)}…
        </span>
      ),
    },
    {
      key: "emp",
      header: "Employee",
      render: (r) => <span className="mono text-xs">{r.employee_id}</span>,
    },
    {
      key: "vendor",
      header: "Vendor",
      render: (r) => <span className="mono text-xs">{r.vendor_id}</span>,
    },
    {
      key: "category",
      header: "Category",
      render: (r) => (
        <span className="capitalize">{r.category.replace("_", " ")}</span>
      ),
    },
    {
      key: "amount",
      header: "Amount",
      align: "right",
      sortable: true,
      sortValue: (r) => Number(r.amount),
      render: (r) => (
        <span className="font-medium text-ink">
          {money(r.amount, r.currency)}
        </span>
      ),
    },
    {
      key: "decision",
      header: "Decision",
      render: (r) => <DecisionBadge decision={r.decision} />,
    },
    {
      key: "risk",
      header: "Risk",
      sortable: true,
      sortValue: (r) => r.risk_score ?? 0,
      render: (r) => (
        <RiskBar
          score={r.risk_score}
          reviewThreshold={settings.data?.review_threshold}
          blockThreshold={settings.data?.block_threshold}
        />
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transactions"
        description="Inspect scored spend events, reason codes, and raw payloads."
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {txns.dataUpdatedAt > 0 && (
              <span className="text-xs text-text-muted">
                Last refresh: {new Date(txns.dataUpdatedAt).toLocaleTimeString("en-IN", { timeZone: tz })}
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

      {/* Filter bar */}
      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface p-4">
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-text-muted">Decision</span>
          <div className="flex flex-wrap gap-1.5">
            {DECISIONS.map((d) => {
              const active = selectedDecisions.includes(d);
              return (
                <button
                  key={d}
                  type="button"
                  onClick={() => toggleDecision(d)}
                  aria-pressed={active}
                  className={cn(
                    "h-10 rounded px-3 text-xs font-semibold transition-colors",
                    active
                      ? "bg-blue-100 text-blue-700 border border-blue-300"
                      : "border border-border-input bg-surface text-text-secondary hover:bg-blue-50",
                  )}
                >
                  {d}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-text-muted">Category</span>
          <Select
            ariaLabel="Filter by category"
            value={category || "all"}
            onValueChange={(v) => updateParam("category", v === "all" ? "" : v)}
            options={CATEGORIES.map((c) => ({
              value: c || "all",
              label: c ? c.replace("_", " ") : "All categories",
            }))}
            className="w-44 capitalize"
          />
        </div>

        <div className="w-36">
          <Input
            label="From"
            type="date"
            value={from}
            onChange={(e) => updateParam("from", e.target.value)}
          />
        </div>

        <div className="w-36">
          <Input
            label="To"
            type="date"
            value={to}
            onChange={(e) => updateParam("to", e.target.value)}
          />
        </div>

        <div className="min-w-[200px] flex-1">
          <Input
            label="Search"
            placeholder="Employee, vendor, or txn ID"
            value={search}
            onChange={(e) => updateParam("search", e.target.value)}
          />
        </div>

        <Button variant="ghost" onClick={clearFilters}>
          Clear filters
        </Button>
      </div>

      <DataTable
        rows={rows}
        columns={columns}
        rowKey={(r) => r.txn_id}
        selectedKey={selectedTxn?.txn_id}
        onRowClick={(r, el) => {
          setReturnEl(el);
          setSelectedTxn(r);
        }}
        loading={txns.isLoading}
        error={txns.error ? { message: txns.error.message } : null}
        onRetry={() => txns.refetch()}
        hasMore={txns.hasNextPage}
        loadingMore={txns.isFetchingNextPage}
        onLoadMore={() => txns.fetchNextPage()}
        mobileCardRender={(r) => (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <DecisionBadge decision={r.decision} />
              <span className="font-semibold text-ink tabular-nums">
                {money(r.amount, r.currency)}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-1 text-xs">
              <span className="text-text-muted">Employee</span>
              <span className="mono text-right">{r.employee_id}</span>
              <span className="text-text-muted">Vendor</span>
              <span className="mono text-right">{r.vendor_id}</span>
              <span className="text-text-muted">Category</span>
              <span className="text-right capitalize">
                {r.category.replace("_", " ")}
              </span>
              <span className="text-text-muted">Time</span>
              <span className="text-right">{dateTime(r.occurred_at, tz)}</span>
            </div>
          </div>
        )}
      />

      <Drawer
        open={selectedTxn !== null}
        onOpenChange={(o) => !o && setSelectedTxn(null)}
        title={
          selectedTxn
            ? `Transaction ${selectedTxn.txn_id.slice(0, 8)}…`
            : "Transaction"
        }
        subtitle={
          selectedTxn
            ? `${selectedTxn.employee_id} · ${selectedTxn.vendor_id}`
            : undefined
        }
        returnFocusTo={returnEl}
      >
        {selectedTxn && (
          <Tabs
            items={[
              {
                value: "overview",
                label: "Overview",
                content: (
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                    <dt className="text-text-muted">Decision</dt>
                    <dd>
                      <DecisionBadge decision={selectedTxn.decision} />
                    </dd>
                    <dt className="text-text-muted">Risk score</dt>
                    <dd>
                      <RiskBar score={selectedTxn.risk_score} />
                    </dd>
                    <dt className="text-text-muted">Rule score</dt>
                    <dd className="mono">
                      {selectedTxn.rule_score !== null && selectedTxn.rule_score !== undefined
                        ? selectedTxn.rule_score.toFixed(2)
                        : "—"}
                    </dd>
                    <dt className="text-text-muted">ML shadow score</dt>
                    <dd className="text-text-secondary">
                      {selectedTxn.shadow_score !== null &&
                      selectedTxn.shadow_score !== undefined ? (
                        <span className="mono">{selectedTxn.shadow_score.toFixed(2)}</span>
                      ) : (
                        "Unavailable — rules remain authoritative"
                      )}
                    </dd>
                    <dt className="text-text-muted">Amount</dt>
                    <dd className="font-semibold tabular-nums">
                      {money(selectedTxn.amount, selectedTxn.currency)}
                    </dd>
                    <dt className="text-text-muted">Employee</dt>
                    <dd className="mono">{selectedTxn.employee_id}</dd>
                    <dt className="text-text-muted">Vendor</dt>
                    <dd className="mono">{selectedTxn.vendor_id}</dd>
                    <dt className="text-text-muted">Category</dt>
                    <dd className="capitalize">
                      {selectedTxn.category.replace("_", " ")}
                    </dd>
                    <dt className="text-text-muted">Channel</dt>
                    <dd className="capitalize">{selectedTxn.channel}</dd>
                    <dt className="text-text-muted">Country</dt>
                    <dd>{selectedTxn.country}</dd>
                    <dt className="text-text-muted">Occurred at</dt>
                    <dd>{dateTime(selectedTxn.occurred_at, tz)}</dd>
                    <dt className="text-text-muted">Scored at</dt>
                    <dd>
                      {selectedTxn.scored_at
                        ? dateTime(selectedTxn.scored_at, tz)
                        : "—"}
                    </dd>
                    <dt className="text-text-muted">Latency</dt>
                    <dd>
                      {selectedTxn.latency_ms !== null &&
                      selectedTxn.latency_ms !== undefined
                        ? ms(selectedTxn.latency_ms)
                        : "—"}
                    </dd>
                    <dt className="text-text-muted">Model version</dt>
                    <dd className="mono">{selectedTxn.model_version ?? "—"}</dd>
                    <dt className="text-text-muted">Score revision</dt>
                    <dd className="mono">{selectedTxn.score_revision}</dd>
                  </dl>
                ),
              },
              {
                value: "reasons",
                label: "Reasons",
                content: (
                  <ReasonList reasons={selectedTxn.reasons as ReasonItem[]} />
                ),
              },
              {
                value: "json",
                label: "Raw JSON",
                content: (
                  <div className="space-y-3">
                    <div className="flex justify-end">
                      <Button
                        variant="secondary"
                        size="sm"
                        icon={<Copy className="h-3.5 w-3.5" />}
                        onClick={() => {
                          navigator.clipboard?.writeText(
                            JSON.stringify(selectedTxn, null, 2),
                          );
                          push("Copied JSON", "info");
                        }}
                      >
                        Copy JSON
                      </Button>
                    </div>
                    <pre className="mono max-h-[60vh] overflow-auto rounded border border-border bg-blue-50 p-3 text-xs text-ink">
                      {JSON.stringify(selectedTxn, null, 2)}
                    </pre>
                  </div>
                ),
              },
            ]}
          />
        )}
      </Drawer>
    </div>
  );
}
