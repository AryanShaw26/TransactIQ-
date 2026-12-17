import { Link } from "react-router-dom";

import { useAuth } from "@/auth/AuthProvider";
import { Logo } from "@/components/brand/Logo";
import { Button } from "@/components/ui/Button";

export function NotFound() {
  const { status, user } = useAuth();
  const dest =
    status === "authenticated"
      ? user?.role === "platform_owner"
        ? "/platform"
        : "/app"
      : "/";

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas px-4 text-center">
      <Logo variant="icon" height={40} />
      <h1 className="mt-6 text-2xl font-semibold text-ink">
        We couldn&apos;t find that page
      </h1>
      <p className="mt-2 max-w-md text-sm text-text-secondary">
        The link may be outdated or the page may have moved.
      </p>
      <div className="mt-6">
        <Link to={dest}>
          <Button variant="primary">
            {status === "authenticated" ? "Go to dashboard" : "Home"}
          </Button>
        </Link>
      </div>
    </div>
  );
}
