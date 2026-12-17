import { AlertTriangle } from "lucide-react";

import { Button } from "@/components/ui/Button";

export function ErrorState({
  title = "Something went wrong",
  message = "We couldn't load this data right now.",
  requestId,
  onRetry,
}: {
  title?: string;
  message?: string;
  requestId?: string | null;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center rounded-lg border border-border bg-surface px-6 py-12 text-center"
    >
      <AlertTriangle
        className="mb-3 h-12 w-12 text-block-fg"
        strokeWidth={1.5}
        aria-hidden="true"
      />
      <h3 className="text-lg font-semibold text-ink">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-text-secondary">{message}</p>
      {requestId && (
        <p className="mt-2 font-mono text-xs text-text-muted">
          Request ID: {requestId}
        </p>
      )}
      {onRetry && (
        <div className="mt-5">
          <Button variant="secondary" onClick={onRetry}>
            Retry
          </Button>
        </div>
      )}
    </div>
  );
}
