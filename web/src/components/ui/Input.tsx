import { forwardRef, useId, useState, type InputHTMLAttributes } from "react";
import { AlertCircle, Eye, EyeOff } from "lucide-react";

import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
  requiredLabel?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    { label, helperText, error, requiredLabel, id, className, ...props },
    ref,
  ) => {
    const autoId = useId();
    const inputId = id ?? autoId;
    const errId = `${inputId}-err`;
    const helpId = `${inputId}-help`;
    const describedBy =
      [error ? errId : null, helperText ? helpId : null]
        .filter(Boolean)
        .join(" ") || undefined;

    return (
      <div className="flex flex-col gap-1.5">
        {label && (
          <label htmlFor={inputId} className="text-sm font-medium text-ink">
            {label}
            {requiredLabel && (
              <span className="ml-1 text-xs font-normal text-text-muted">
                (required)
              </span>
            )}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn(
            "h-10 w-full rounded bg-surface px-3 text-sm text-ink placeholder:text-text-muted border transition-colors duration-150",
            error ? "border-block-fg" : "border-border-input hover:border-ink",
            "disabled:bg-disabled-bg disabled:text-disabled-fg disabled:cursor-not-allowed",
            className,
          )}
          {...props}
        />
        {helperText && !error && (
          <p id={helpId} className="text-xs text-text-muted">
            {helperText}
          </p>
        )}
        {error && (
          <p
            id={errId}
            className="flex items-center gap-1 text-xs text-block-fg"
            role="alert"
          >
            <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}
      </div>
    );
  },
);
Input.displayName = "Input";

function scorePassword(pw: string): { score: number; label: string } {
  if (!pw) return { score: 0, label: "" };
  let pts = 0;
  if (pw.length >= 10) pts += 1;
  if (pw.length >= 14) pts += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) pts += 1;
  if (/\d/.test(pw) || /[^A-Za-z0-9]/.test(pw)) pts += 1;
  const labels = ["Weak", "Weak", "Fair", "Good", "Strong"];
  return { score: pts, label: labels[pts] };
}

export interface PasswordInputProps extends Omit<InputProps, "type"> {
  showStrength?: boolean;
}

export const PasswordInput = forwardRef<HTMLInputElement, PasswordInputProps>(
  (
    {
      showStrength = false,
      value,
      defaultValue,
      onChange,
      label,
      helperText,
      error,
      requiredLabel,
      id,
      className,
      ...props
    },
    ref,
  ) => {
    const [visible, setVisible] = useState(false);
    const [internalVal, setInternalVal] = useState(String(defaultValue ?? ""));
    const autoId = useId();
    const inputId = id ?? autoId;
    const errId = `${inputId}-err`;
    const helpId = `${inputId}-help`;
    const describedBy =
      [error ? errId : null, helperText ? helpId : null]
        .filter(Boolean)
        .join(" ") || undefined;

    const currentVal = value !== undefined ? String(value) : internalVal;
    const strength = showStrength ? scorePassword(currentVal) : null;

    const segmentColor = (idx: number) => {
      if (!strength || strength.score === 0 || idx >= strength.score)
        return "bg-border";
      if (strength.score <= 1) return "bg-block-solid";
      if (strength.score === 2) return "bg-review-solid";
      return "bg-approve-solid";
    };

    return (
      <div className="flex flex-col gap-1.5">
        {label && (
          <label htmlFor={inputId} className="text-sm font-medium text-ink">
            {label}
            {requiredLabel && (
              <span className="ml-1 text-xs font-normal text-text-muted">
                (required)
              </span>
            )}
          </label>
        )}
        <div className="relative">
          <input
            ref={ref}
            id={inputId}
            type={visible ? "text" : "password"}
            value={value}
            defaultValue={defaultValue}
            onChange={(e) => {
              if (value === undefined) setInternalVal(e.target.value);
              onChange?.(e);
            }}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            className={cn(
              "h-10 w-full rounded bg-surface pl-3 pr-10 text-sm text-ink placeholder:text-text-muted border transition-colors duration-150",
              error
                ? "border-block-fg"
                : "border-border-input hover:border-ink",
              className,
            )}
            {...props}
          />
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            aria-label={visible ? "Hide password" : "Show password"}
            className="absolute right-1 top-1/2 -translate-y-1/2 flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:text-ink"
          >
            {visible ? (
              <EyeOff className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Eye className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>

        {showStrength && currentVal.length > 0 && strength && (
          <div className="flex items-center gap-2 pt-0.5">
            <div className="grid flex-1 grid-cols-4 gap-1" aria-hidden="true">
              {[0, 1, 2, 3].map((i) => (
                <div
                  key={i}
                  className={cn(
                    "h-1 rounded-full transition-colors",
                    segmentColor(i),
                  )}
                />
              ))}
            </div>
            <span className="text-xs font-medium text-text-muted">
              {strength.label}
            </span>
          </div>
        )}

        {helperText && !error && (
          <p id={helpId} className="text-xs text-text-muted">
            {helperText}
          </p>
        )}
        {error && (
          <p
            id={errId}
            className="flex items-center gap-1 text-xs text-block-fg"
            role="alert"
          >
            <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}
      </div>
    );
  },
);
PasswordInput.displayName = "PasswordInput";
