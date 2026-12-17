import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Logo } from "@/components/brand/Logo";

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center bg-canvas px-4 pt-12 pb-10">
      <Link to="/" aria-label="TransactIQ home" className="mb-8">
        <Logo variant="full" height={40} />
      </Link>
      <main className="w-full max-w-[440px] rounded-lg border border-border bg-surface p-8">
        {children}
      </main>
      <footer className="mt-6 text-xs text-text-muted">
        <Link to="/" className="hover:text-ink hover:underline">
          Back to TransactIQ home
        </Link>
      </footer>
    </div>
  );
}
