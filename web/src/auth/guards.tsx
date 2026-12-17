import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "@/auth/AuthProvider";
import { Skeleton } from "@/components/feedback/Skeleton";
import { Forbidden } from "@/pages/errors/Forbidden";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
        <div className="w-full max-w-md space-y-3">
          <Skeleton className="h-8 w-40" />
          <Skeleton className="h-32 w-full" />
        </div>
      </div>
    );
  }

  if (status === "unauthenticated") {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  return <>{children}</>;
}

export function RequirePlatformOwner({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return null;
  if (user.role !== "platform_owner") {
    return <Forbidden backTo="/app" />;
  }
  return <>{children}</>;
}

export function RequireOrgUser({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return null;
  if (user.role === "platform_owner") {
    return <Navigate to="/platform" replace />;
  }
  return <>{children}</>;
}

export function RequireFinanceOrAdmin({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return null;
  if (user.role !== "org_admin" && user.role !== "finance_user") {
    return <Forbidden backTo="/app/profile" />;
  }
  return <>{children}</>;
}
