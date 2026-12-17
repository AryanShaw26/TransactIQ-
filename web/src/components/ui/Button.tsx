import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Loader2 } from "lucide-react";

import { cn } from "@/lib/cn";

export type ButtonVariant =
  "primary" | "secondary" | "ghost" | "destructive" | "link";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  icon?: ReactNode;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-primary-foreground hover:bg-primary-hover active:bg-primary-pressed disabled:bg-disabled-bg disabled:text-disabled-fg",
  secondary:
    "bg-surface text-ink border border-border-input hover:bg-blue-50 disabled:bg-disabled-bg disabled:text-disabled-fg disabled:border-border",
  ghost:
    "bg-transparent text-blue-700 hover:bg-blue-50 disabled:text-disabled-fg disabled:hover:bg-transparent",
  destructive:
    "bg-surface text-block-fg border border-block-fg hover:bg-block-bg disabled:bg-disabled-bg disabled:text-disabled-fg disabled:border-border",
  link: "bg-transparent text-blue-700 hover:underline px-0 h-auto",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-sm rounded",
  md: "h-10 px-4 text-sm rounded",
  lg: "h-12 px-5 text-base rounded",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "primary",
      size = "md",
      loading = false,
      disabled,
      icon,
      children,
      type = "button",
      ...props
    },
    ref,
  ) => {
    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || loading}
        aria-busy={loading || undefined}
        className={cn(
          "inline-flex items-center justify-center gap-2 font-medium transition-colors duration-150 whitespace-nowrap select-none",
          variantClasses[variant],
          variant !== "link" && sizeClasses[size],
          (disabled || loading) && "cursor-not-allowed",
          className,
        )}
        {...props}
      >
        {loading ? (
          <Loader2
            className="h-4 w-4 animate-spin shrink-0"
            aria-hidden="true"
          />
        ) : (
          icon
        )}
        <span>{children}</span>
      </button>
    );
  },
);

Button.displayName = "Button";
