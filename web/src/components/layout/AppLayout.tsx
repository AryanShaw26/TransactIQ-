import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowLeftRight,
  BarChart3,
  Building2,
  CheckSquare,
  Flame,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  User,
  X,
} from "lucide-react";

import {
  api,
  getDataSource,
  subscribeDataSource,
  type DataSource,
} from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { Logo } from "@/components/brand/Logo";
import { Banner } from "@/components/feedback/Banner";
import { DemoPill } from "@/components/feedback/DemoPill";
import { LivePill } from "@/components/feedback/LivePill";
import { useToast } from "@/components/feedback/Toast";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  end?: boolean;
  v2?: boolean;
}

const ORG_PRIMARY_NAV: NavItem[] = [
  { to: "/app", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/app/transactions", label: "Transactions", icon: ArrowLeftRight },
  { to: "/app/alerts", label: "Alerts", icon: AlertTriangle },
  { to: "/app/review", label: "Review Queue", icon: CheckSquare },
  { to: "/app/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/app/system", label: "System Health", icon: Activity },
  { to: "/app/simulator", label: "Attack Simulator", icon: Flame, v2: true },
];

const ORG_SECONDARY_NAV: NavItem[] = [
  { to: "/app/settings", label: "Settings", icon: Settings },
  { to: "/app/profile", label: "Profile", icon: User },
];

const PLATFORM_NAV: NavItem[] = [
  {
    to: "/platform",
    label: "Companies & Licences",
    icon: Building2,
    end: true,
  },
  { to: "/platform/profile", label: "Profile", icon: User },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const { push } = useToast();
  const location = useLocation();

  const [dataSource, setDataSource] = useState<DataSource>(() =>
    getDataSource(),
  );
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [offline, setOffline] = useState(() =>
    typeof navigator !== "undefined" ? !navigator.onLine : false,
  );
  const [resending, setResending] = useState(false);

  useEffect(() => {
    return subscribeDataSource(setDataSource);
  }, []);

  useEffect(() => {
    const onOnline = () => setOffline(false);
    const onOffline = () => setOffline(true);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    setMobileNavOpen(false);
    setMenuOpen(false);
  }, [location.pathname]);

  if (!user) return null;

  const isPlatformOwner = user.role === "platform_owner";
  const isFinanceOrAdmin =
    user.role === "org_admin" || user.role === "finance_user";

  const primaryNav = isPlatformOwner
    ? PLATFORM_NAV
    : isFinanceOrAdmin
      ? ORG_PRIMARY_NAV
      : [];
  const secondaryNav = isPlatformOwner ? [] : ORG_SECONDARY_NAV;
  const homeTo = isPlatformOwner
    ? "/platform"
    : isFinanceOrAdmin
      ? "/app"
      : "/app/profile";

  const initials = user.name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");

  const handleResend = async () => {
    setResending(true);
    try {
      const { error } = await api.POST("/v1/auth/resend-verification");
      if (error) throw normalizeApiError(error);
      push("Verification email sent.", "success");
    } catch (err) {
      push(normalizeApiError(err).message, "error");
    } finally {
      setResending(false);
    }
  };

  const renderNavLink = (item: NavItem, railOnly = false) => {
    const Icon = item.icon;
    return (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.end}
        title={railOnly ? item.label : undefined}
        aria-label={railOnly ? item.label : undefined}
        className={({ isActive }) =>
          cn(
            "relative flex h-10 items-center gap-3 rounded px-3 text-sm font-medium transition-colors duration-150",
            railOnly && "justify-center px-0",
            isActive
              ? "bg-blue-100 text-blue-700 before:absolute before:left-0 before:top-1.5 before:bottom-1.5 before:w-[3px] before:rounded-r before:bg-blue-600"
              : "text-text-secondary hover:bg-blue-50 hover:text-ink",
          )
        }
      >
        {({ isActive }) => (
          <>
            <Icon
              className={cn(
                "h-5 w-5 shrink-0",
                isActive ? "text-blue-600" : "text-current",
              )}
              strokeWidth={1.75}
              aria-hidden="true"
            />
            {!railOnly && <span className="flex-1 truncate">{item.label}</span>}
            {!railOnly && item.v2 && (
              <span className="rounded-sm bg-blue-50 border border-blue-200 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700">
                V2
              </span>
            )}
          </>
        )}
      </NavLink>
    );
  };

  return (
    <div className="flex min-h-screen bg-canvas text-ink">
      <a
        href="#app-main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-foreground"
      >
        Skip to content
      </a>

      {/* Desktop Sidebar (240px >= 1024px) */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-border bg-surface lg:flex">
        <div className="flex h-14 items-center px-4">
          <Link to={homeTo} aria-label="TransactIQ home">
            <Logo variant="full" height={28} />
          </Link>
        </div>
        <nav
          aria-label="Sidebar"
          className="flex flex-1 flex-col justify-between p-3"
        >
          <div className="space-y-1">
            {primaryNav.map((item) => renderNavLink(item, false))}
          </div>
          {secondaryNav.length > 0 && (
            <div className="space-y-1 border-t border-border pt-3">
              {secondaryNav.map((item) => renderNavLink(item, false))}
            </div>
          )}
        </nav>
      </aside>

      {/* Tablet Icon Rail (64px, 768..1023px) */}
      <aside className="hidden w-16 shrink-0 flex-col border-r border-border bg-surface md:flex lg:hidden">
        <div className="flex h-14 items-center justify-center">
          <Link to={homeTo} aria-label="TransactIQ home">
            <Logo variant="icon" height={28} />
          </Link>
        </div>
        <nav
          aria-label="Sidebar"
          className="flex flex-1 flex-col justify-between p-2"
        >
          <div className="space-y-1">
            {primaryNav.map((item) => renderNavLink(item, true))}
          </div>
          {secondaryNav.length > 0 && (
            <div className="space-y-1 border-t border-border pt-2">
              {secondaryNav.map((item) => renderNavLink(item, true))}
            </div>
          )}
        </nav>
      </aside>

      {/* Mobile Drawer (< 768px) */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-ink/30"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-10 flex w-64 flex-col bg-surface shadow-drawer">
            <div className="flex h-14 items-center justify-between border-b border-border px-4">
              <Logo variant="full" height={28} />
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileNavOpen(false)}
                className="flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-blue-50"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav
              aria-label="Mobile navigation"
              className="flex flex-1 flex-col justify-between p-3"
            >
              <div className="space-y-1">
                {primaryNav.map((item) => renderNavLink(item, false))}
              </div>
              {secondaryNav.length > 0 && (
                <div className="space-y-1 border-t border-border pt-3">
                  {secondaryNav.map((item) => renderNavLink(item, false))}
                </div>
              )}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar (56px) */}
        <header className="flex h-14 items-center justify-between border-b border-border bg-surface px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation"
              className="flex h-9 w-9 items-center justify-center rounded text-ink hover:bg-blue-50 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <Link to={homeTo} className="md:hidden" aria-label="TransactIQ">
              <Logo variant="icon" height={28} />
            </Link>
            <span className="hidden text-sm font-medium text-text-secondary sm:inline">
              {user.company ? user.company.name : "Platform Administration"}
            </span>
            {dataSource === "demo" && !isPlatformOwner && <DemoPill />}
            {dataSource === "live" && !isPlatformOwner && <LivePill />}
            {dataSource === null && !isPlatformOwner && (
              <span className="rounded-sm bg-disabled-bg px-2 py-0.5 text-xs font-medium text-text-secondary">
                Data source unknown
              </span>
            )}
          </div>

          {/* User menu */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
              aria-label="User menu"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-100 text-xs font-semibold text-blue-700 hover:bg-blue-200"
            >
              {initials || "U"}
            </button>

            {menuOpen && (
              <div
                role="menu"
                className="absolute right-0 top-11 z-40 w-60 rounded-lg border border-border bg-surface p-2 shadow-popover"
              >
                <div className="border-b border-border px-3 py-2">
                  <p className="text-sm font-semibold text-ink truncate">
                    {user.name}
                  </p>
                  <p className="text-xs text-text-muted truncate">
                    {user.email}
                  </p>
                </div>
                <div className="py-1">
                  <Link
                    to={isPlatformOwner ? "/platform/profile" : "/app/profile"}
                    role="menuitem"
                    className="flex items-center gap-2 rounded-sm px-3 py-2 text-sm text-ink hover:bg-blue-50"
                  >
                    <User
                      className="h-4 w-4 text-text-muted"
                      aria-hidden="true"
                    />
                    <span>Profile</span>
                  </Link>
                  {!isPlatformOwner && (
                    <Link
                      to="/app/settings"
                      role="menuitem"
                      className="flex items-center gap-2 rounded-sm px-3 py-2 text-sm text-ink hover:bg-blue-50"
                    >
                      <Settings
                        className="h-4 w-4 text-text-muted"
                        aria-hidden="true"
                      />
                      <span>Settings</span>
                    </Link>
                  )}
                </div>
                <div className="border-t border-border pt-1">
                  <button
                    type="button"
                    role="menuitem"
                    onClick={logout}
                    className="flex w-full items-center gap-2 rounded-sm px-3 py-2 text-left text-sm text-block-fg hover:bg-block-bg"
                  >
                    <LogOut className="h-4 w-4" aria-hidden="true" />
                    <span>Log out</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </header>

        {offline && (
          <Banner variant="warning">You appear to be offline.</Banner>
        )}

        {!user.email_verified && (
          <Banner
            variant="warning"
            action={
              <Button
                variant="secondary"
                size="sm"
                loading={resending}
                onClick={handleResend}
              >
                Resend
              </Button>
            }
          >
            Verify your email to secure your account.
          </Banner>
        )}

        {dataSource === "demo" && !isPlatformOwner && (
          <Banner variant="info">
            You&apos;re viewing demo data. Figures are illustrative, not
            measured performance.
          </Banner>
        )}

        <main
          id="app-main"
          className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6"
        >
          <Outlet />
        </main>
      </div>
    </div>
  );
}
