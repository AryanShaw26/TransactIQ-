import { lazy, Suspense, type ReactNode } from "react";
import { Outlet, Route, Routes } from "react-router-dom";

import {
  RequireAuth,
  RequireFinanceOrAdmin,
  RequireOrgUser,
  RequirePlatformOwner,
} from "@/auth/guards";
import { Skeleton } from "@/components/feedback/Skeleton";
import { AppLayout } from "@/components/layout/AppLayout";
import { Forbidden } from "@/pages/errors/Forbidden";

const Alerts = lazy(() =>
  import("@/pages/app/Alerts").then((module) => ({ default: module.Alerts })),
);
const Analytics = lazy(() =>
  import("@/pages/app/Analytics").then((module) => ({
    default: module.Analytics,
  })),
);
const AttackSimulator = lazy(() =>
  import("@/pages/app/AttackSimulator").then((module) => ({
    default: module.AttackSimulator,
  })),
);
const Dashboard = lazy(() =>
  import("@/pages/app/Dashboard").then((module) => ({
    default: module.Dashboard,
  })),
);
const Profile = lazy(() =>
  import("@/pages/app/Profile").then((module) => ({ default: module.Profile })),
);
const ReviewQueue = lazy(() =>
  import("@/pages/app/ReviewQueue").then((module) => ({
    default: module.ReviewQueue,
  })),
);
const Settings = lazy(() =>
  import("@/pages/app/Settings").then((module) => ({
    default: module.Settings,
  })),
);
const SystemHealth = lazy(() =>
  import("@/pages/app/SystemHealth").then((module) => ({
    default: module.SystemHealth,
  })),
);
const Transactions = lazy(() =>
  import("@/pages/app/Transactions").then((module) => ({
    default: module.Transactions,
  })),
);
const NotFound = lazy(() =>
  import("@/pages/errors/NotFound").then((module) => ({
    default: module.NotFound,
  })),
);
const PlatformConsole = lazy(() =>
  import("@/pages/platform/PlatformConsole").then((module) => ({
    default: module.PlatformConsole,
  })),
);
const CheckEmail = lazy(() =>
  import("@/pages/public/CheckEmail").then((module) => ({
    default: module.CheckEmail,
  })),
);
const ForgotPassword = lazy(() =>
  import("@/pages/public/ForgotPassword").then((module) => ({
    default: module.ForgotPassword,
  })),
);
const Landing = lazy(() =>
  import("@/pages/public/Landing").then((module) => ({
    default: module.Landing,
  })),
);
const Login = lazy(() =>
  import("@/pages/public/Login").then((module) => ({ default: module.Login })),
);
const Register = lazy(() =>
  import("@/pages/public/Register").then((module) => ({
    default: module.Register,
  })),
);
const ResetPassword = lazy(() =>
  import("@/pages/public/ResetPassword").then((module) => ({
    default: module.ResetPassword,
  })),
);
const VerifyEmail = lazy(() =>
  import("@/pages/public/VerifyEmail").then((module) => ({
    default: module.VerifyEmail,
  })),
);

function FinancePage({ children }: { children: ReactNode }) {
  return <RequireFinanceOrAdmin>{children}</RequireFinanceOrAdmin>;
}

export function AppRoutes() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
          <div className="w-full max-w-md space-y-3" aria-busy="true">
            <Skeleton className="h-8 w-40" />
            <Skeleton className="h-32 w-full" />
          </div>
        </div>
      }
    >
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/check-email" element={<CheckEmail />} />

        <Route
          element={
            <RequireAuth>
              <Outlet />
            </RequireAuth>
          }
        >
          <Route
            element={
              <RequireOrgUser>
                <AppLayout />
              </RequireOrgUser>
            }
          >
            <Route
              path="/app"
              element={
                <FinancePage>
                  <Dashboard />
                </FinancePage>
              }
            />
            <Route
              path="/app/transactions"
              element={
                <FinancePage>
                  <Transactions />
                </FinancePage>
              }
            />
            <Route
              path="/app/alerts"
              element={
                <FinancePage>
                  <Alerts />
                </FinancePage>
              }
            />
            <Route
              path="/app/review"
              element={
                <FinancePage>
                  <ReviewQueue />
                </FinancePage>
              }
            />
            <Route
              path="/app/analytics"
              element={
                <FinancePage>
                  <Analytics />
                </FinancePage>
              }
            />
            <Route
              path="/app/system"
              element={
                <FinancePage>
                  <SystemHealth />
                </FinancePage>
              }
            />
            <Route
              path="/app/simulator"
              element={
                <FinancePage>
                  <AttackSimulator />
                </FinancePage>
              }
            />
            <Route path="/app/settings" element={<Settings />} />
            <Route path="/app/profile" element={<Profile />} />
          </Route>

          <Route
            element={
              <RequirePlatformOwner>
                <AppLayout />
              </RequirePlatformOwner>
            }
          >
            <Route path="/platform" element={<PlatformConsole />} />
            <Route path="/platform/profile" element={<Profile />} />
          </Route>
        </Route>

        <Route path="/forbidden" element={<Forbidden />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}
