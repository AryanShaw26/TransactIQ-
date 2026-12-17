import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Info,
  ShieldAlert,
  X,
} from "lucide-react";

import { cn } from "@/lib/cn";

type ToastKind = "info" | "success" | "warning" | "error";

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  push: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const push = useCallback(
    (message: string, kind: ToastKind = "info") => {
      const id = Date.now() + Math.random();
      setItems((prev) => [...prev, { id, kind, message }]);
      const ttl = kind === "error" ? 8000 : 5000;
      window.setTimeout(() => dismiss(id), ttl);
    },
    [dismiss],
  );

  const stripe: Record<ToastKind, string> = {
    info: "border-l-blue-600",
    success: "border-l-approve-solid",
    warning: "border-l-review-solid",
    error: "border-l-block-solid",
  };

  const iconFor = (k: ToastKind) => {
    if (k === "success")
      return (
        <CheckCircle2
          className="h-4 w-4 text-approve-fg shrink-0"
          aria-hidden="true"
        />
      );
    if (k === "warning")
      return (
        <AlertTriangle
          className="h-4 w-4 text-review-fg shrink-0"
          aria-hidden="true"
        />
      );
    if (k === "error")
      return (
        <ShieldAlert
          className="h-4 w-4 text-block-fg shrink-0"
          aria-hidden="true"
        />
      );
    return (
      <Info className="h-4 w-4 text-blue-600 shrink-0" aria-hidden="true" />
    );
  };

  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div
        className="pointer-events-none fixed right-4 top-4 z-50 flex w-full max-w-sm flex-col gap-2 md:bottom-4 md:top-auto"
        aria-live="polite"
      >
        {items.map((t) => (
          <div
            key={t.id}
            role={t.kind === "error" ? "alert" : "status"}
            aria-live={t.kind === "error" ? "assertive" : "polite"}
            className={cn(
              "pointer-events-auto flex items-start gap-3 rounded border border-border border-l-4 bg-surface p-3.5 text-sm text-ink shadow-popover",
              stripe[t.kind],
            )}
          >
            {iconFor(t.kind)}
            <span className="flex-1">{t.message}</span>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              aria-label="Dismiss notification"
              className="rounded-sm p-0.5 text-text-muted hover:text-ink"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}
