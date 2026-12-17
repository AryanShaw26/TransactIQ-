import { useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Skeleton } from "@/components/feedback/Skeleton";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  sortable?: boolean;
  sortValue?: (row: T) => string | number;
  render: (row: T) => ReactNode;
  mobileLabel?: string;
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  onRowClick,
  selectedKey,
  loading = false,
  error = null,
  onRetry,
  emptyTitle = "No items found",
  emptyDescription = "Try adjusting your filters.",
  hasMore = false,
  loadingMore = false,
  onLoadMore,
  mobileCardRender,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string | number;
  onRowClick?: (row: T, el: HTMLElement | null) => void;
  selectedKey?: string | number | null;
  loading?: boolean;
  error?: { message: string; requestId?: string | null } | null;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyDescription?: string;
  hasMore?: boolean;
  loadingMore?: boolean;
  onLoadMore?: () => void;
  mobileCardRender?: (row: T) => ReactNode;
}) {
  const [sortCol, setSortCol] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  if (loading) {
    return (
      <div
        className="overflow-hidden rounded border border-border bg-surface p-4"
        aria-busy="true"
      >
        <div className="space-y-2.5">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-full" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <ErrorState
        message={error.message}
        requestId={error.requestId}
        onRetry={onRetry}
      />
    );
  }

  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  const activeCol = columns.find((c) => c.key === sortCol && c.sortValue);
  const sortedRows = activeCol?.sortValue
    ? [...rows].sort((a, b) => {
        const av = activeCol.sortValue!(a);
        const bv = activeCol.sortValue!(b);
        const cmp = av < bv ? -1 : av > bv ? 1 : 0;
        return sortDir === "asc" ? cmp : -cmp;
      })
    : rows;

  const toggleSort = (key: string) => {
    if (sortCol === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortCol(key);
      setSortDir("asc");
    }
  };

  return (
    <div className="space-y-3">
      {/* Desktop / tablet table */}
      <div className="hidden overflow-x-auto rounded border border-border bg-surface md:block">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="sticky top-0 border-b border-border bg-surface text-xs font-medium text-text-muted">
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  aria-sort={
                    col.sortable && sortCol === col.key
                      ? sortDir === "asc"
                        ? "ascending"
                        : "descending"
                      : undefined
                  }
                  className={cn(
                    "h-10 px-4 whitespace-nowrap",
                    col.align === "right" && "text-right",
                  )}
                >
                  {col.sortable && col.sortValue ? (
                    <button
                      type="button"
                      onClick={() => toggleSort(col.key)}
                      className={cn(
                        "inline-flex items-center gap-1 hover:text-ink",
                        col.align === "right" && "flex-row-reverse",
                      )}
                    >
                      <span>{col.header}</span>
                      {sortCol === col.key &&
                        (sortDir === "asc" ? (
                          <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                        ) : (
                          <ArrowDown
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                          />
                        ))}
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sortedRows.map((row) => {
              const key = rowKey(row);
              const selected = selectedKey === key;
              return (
                <tr
                  key={key}
                  tabIndex={onRowClick ? 0 : undefined}
                  onClick={(e) => onRowClick?.(row, e.currentTarget)}
                  onKeyDown={(e) => {
                    if (onRowClick && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      onRowClick(row, e.currentTarget);
                    }
                  }}
                  className={cn(
                    "h-11 border-b border-border last:border-b-0 transition-colors duration-150",
                    onRowClick && "cursor-pointer hover:bg-blue-50",
                    selected && "bg-blue-100",
                  )}
                >
                  {columns.map((col) => (
                    <td
                      key={col.key}
                      className={cn(
                        "px-4 py-2 whitespace-nowrap",
                        col.align === "right" && "text-right tabular-nums",
                      )}
                    >
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile stacked cards (< 768px) */}
      <div className="space-y-2.5 md:hidden">
        {sortedRows.map((row) => {
          const key = rowKey(row);
          return (
            <div
              key={key}
              tabIndex={onRowClick ? 0 : undefined}
              onClick={(e) => onRowClick?.(row, e.currentTarget)}
              onKeyDown={(e) => {
                if (onRowClick && (e.key === "Enter" || e.key === " ")) {
                  e.preventDefault();
                  onRowClick(row, e.currentTarget);
                }
              }}
              className="rounded border border-border bg-surface p-3.5 text-sm"
            >
              {mobileCardRender ? (
                mobileCardRender(row)
              ) : (
                <div className="space-y-1.5">
                  {columns.map((col) => (
                    <div
                      key={col.key}
                      className="flex items-center justify-between gap-2"
                    >
                      <span className="text-xs text-text-muted">
                        {col.mobileLabel ?? col.header}
                      </span>
                      <span>{col.render(row)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Pagination footer */}
      {(onLoadMore || sortedRows.length > 0) && (
        <div className="flex items-center justify-between text-xs text-text-muted">
          <span>Showing {sortedRows.length} items</span>
          {hasMore && onLoadMore && (
            <Button
              variant="secondary"
              size="sm"
              loading={loadingMore}
              onClick={onLoadMore}
            >
              Load more
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
