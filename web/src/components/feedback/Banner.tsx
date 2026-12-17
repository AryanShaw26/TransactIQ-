import type { ReactNode } from "react";
import { AlertTriangle, Info, ShieldAlert } from "lucide-react";

import { cn } from "@/lib/cn";

type BannerVariant = "info" | "warning" | "error";

const styles: Record<BannerVariant, string> = {
  info: "bg-info-bg text-info-fg border-blue-200",
  warning: "bg-review-bg text-review-fg border-amber-200",
  error: "bg-block-bg text-block-fg border-red-200",
};

const icons: Record<BannerVariant, typeof Info> = {
  info: Info,
  warning: AlertTriangle,
  error: ShieldAlert,
};

export function Banner({
  variant = "info",
  children,
  action,
  className,
}: {
  variant?: BannerVariant;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  const Icon = icons[variant];
  return (
    <div
      role={variant === "error" ? "alert" : "status"}
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 border-b px-6 py-2.5 text-sm font-medium",
        styles[variant],
        className,
      )}
    >
      <div className="flex items-center gap-2">
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>{children}</span>
      </div>
      {action && <div>{action}</div>}
    </div>
  );
}
