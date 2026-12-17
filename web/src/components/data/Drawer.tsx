import type { ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";

export function Drawer({
  open,
  onOpenChange,
  title,
  subtitle,
  children,
  footer,
  returnFocusTo,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
  returnFocusTo?: HTMLElement | null;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/30" />
        <Dialog.Content
          onCloseAutoFocus={(e) => {
            if (returnFocusTo) {
              e.preventDefault();
              returnFocusTo.focus();
            }
          }}
          className="fixed right-0 top-0 z-50 flex h-full w-full max-w-[480px] flex-col bg-surface shadow-drawer md:rounded-l-lg"
        >
          <div className="flex items-start justify-between gap-3 border-b border-border px-6 py-4">
            <div>
              <Dialog.Title className="text-lg font-semibold text-ink">
                {title}
              </Dialog.Title>
              {subtitle && (
                <Dialog.Description className="mt-0.5 text-xs text-text-muted">
                  {subtitle}
                </Dialog.Description>
              )}
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                aria-label="Close drawer"
                className="flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-blue-50 hover:text-ink"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </Dialog.Close>
          </div>
          <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
          {footer && (
            <div className="border-t border-border bg-surface px-6 py-4">
              {footer}
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
