import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowDown,
  BarChart3,
  Building2,
  CheckCircle2,
  ChevronDown,
  Cpu,
  Eye,
  FileSearch,
  Layers,
  Menu,
  ShieldCheck,
  X,
} from "lucide-react";

import { Logo } from "@/components/brand/Logo";
import { DemoPill } from "@/components/feedback/DemoPill";
import { RoadmapBadge } from "@/components/feedback/RoadmapBadge";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { DashboardPreview } from "@/pages/public/landing/DashboardPreview";

const USE_CASES = [
  {
    id: "card",
    label: "Card spend",
    patterns: [
      {
        title: "Split purchases",
        detail:
          "Multiple card charges just below the approval limit to the same vendor in one hour.",
      },
      {
        title: "Impossible travel",
        detail:
          "In-person card transactions in two distant countries within a short travel window.",
      },
    ],
  },
  {
    id: "claims",
    label: "Expense claims",
    patterns: [
      {
        title: "Velocity burst",
        detail:
          "Sudden cluster of reimbursement claims across unrelated categories.",
      },
      {
        title: "Amount outlier",
        detail:
          "Claim amount far above the employee's historical spending baseline.",
      },
    ],
  },
  {
    id: "invoices",
    label: "Vendor invoices",
    patterns: [
      {
        title: "Duplicate invoice",
        detail:
          "Same vendor, invoice number, and amount submitted across separate batches.",
      },
      {
        title: "New vendor, large amount",
        detail:
          "First-time vendor receiving a high-value payout without prior history.",
      },
    ],
  },
  {
    id: "payroll",
    label: "Payroll",
    patterns: [
      {
        title: "Off-hours adjustments",
        detail:
          "Unexpected off-cycle disbursements outside standard payroll windows.",
      },
      {
        title: "Repeated round amounts",
        detail:
          "Unusual recurring round-figure payouts that warrant finance review.",
      },
    ],
  },
];

const FAQS = [
  {
    q: "What is TransactIQ?",
    a: "A platform that will score corporate spend events and help teams review risky ones.",
  },
  {
    q: "Is it processing real transactions today?",
    a: "No. This preview runs on clearly labelled demo data. Live processing is planned.",
  },
  {
    q: "How are decisions explained?",
    a: "Each decision lists the rules and model factors behind it; the preview shows examples.",
  },
  {
    q: "Is my company's data separate from others'?",
    a: "Yes. Every account belongs to one company and all data is scoped to it.",
  },
  {
    q: "How is my password protected?",
    a: "It is hashed with argon2id and never stored or logged in plain text.",
  },
  {
    q: "What is on the roadmap?",
    a: "Live ingestion and scoring, real-time alerts, analytics at scale and receipt analysis.",
  },
];

export function Landing() {
  const [scrolled, setScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeUseCase, setActiveUseCase] = useState("card");
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const currentCase =
    USE_CASES.find((u) => u.id === activeUseCase) ?? USE_CASES[0];

  return (
    <div className="min-h-screen bg-surface text-ink">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-foreground"
      >
        Skip to content
      </a>

      {/* Sticky Navigation */}
      <header
        className={cn(
          "sticky top-0 z-30 h-16 bg-surface transition-colors",
          scrolled && "border-b border-border",
        )}
      >
        <div className="mx-auto flex h-full max-w-[1120px] items-center justify-between px-4 sm:px-6">
          <Link
            to="/"
            aria-label="TransactIQ home"
            className="flex items-center"
          >
            <Logo variant="full" height={32} />
          </Link>

          <nav
            aria-label="Primary"
            className="hidden items-center gap-7 text-sm font-medium text-text-secondary md:flex"
          >
            <a href="#how-it-works" className="hover:text-ink">
              How it works
            </a>
            <a href="#features" className="hover:text-ink">
              Features
            </a>
            <a href="#use-cases" className="hover:text-ink">
              Use cases
            </a>
            <a href="#faq" className="hover:text-ink">
              FAQ
            </a>
          </nav>

          <div className="hidden items-center gap-2 md:flex">
            <Link to="/login">
              <Button variant="ghost">Log in</Button>
            </Link>
            <Link to="/register">
              <Button variant="primary">Get started</Button>
            </Link>
          </div>

          <button
            type="button"
            className="flex h-10 w-10 items-center justify-center rounded text-ink hover:bg-blue-50 md:hidden"
            aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((v) => !v)}
          >
            {mobileMenuOpen ? (
              <X className="h-5 w-5" />
            ) : (
              <Menu className="h-5 w-5" />
            )}
          </button>
        </div>

        {mobileMenuOpen && (
          <div className="border-b border-border bg-surface px-4 pb-5 pt-2 shadow-popover md:hidden">
            <nav
              aria-label="Mobile"
              className="flex flex-col gap-3 text-sm font-medium text-text-secondary"
            >
              <a
                href="#how-it-works"
                onClick={() => setMobileMenuOpen(false)}
                className="py-1.5 hover:text-ink"
              >
                How it works
              </a>
              <a
                href="#features"
                onClick={() => setMobileMenuOpen(false)}
                className="py-1.5 hover:text-ink"
              >
                Features
              </a>
              <a
                href="#use-cases"
                onClick={() => setMobileMenuOpen(false)}
                className="py-1.5 hover:text-ink"
              >
                Use cases
              </a>
              <a
                href="#faq"
                onClick={() => setMobileMenuOpen(false)}
                className="py-1.5 hover:text-ink"
              >
                FAQ
              </a>
              <div className="mt-2 flex flex-col gap-2">
                <Link to="/login" onClick={() => setMobileMenuOpen(false)}>
                  <Button variant="secondary" className="w-full">
                    Log in
                  </Button>
                </Link>
                <Link to="/register" onClick={() => setMobileMenuOpen(false)}>
                  <Button variant="primary" className="w-full">
                    Get started
                  </Button>
                </Link>
              </div>
            </nav>
          </div>
        )}
      </header>

      <main id="main-content">
        {/* 1. Hero */}
        <section
          className="py-16 md:py-24"
          style={{
            background: "linear-gradient(180deg, #F3F8FF 0%, #FFFFFF 100%)",
          }}
        >
          <div className="mx-auto grid max-w-[1120px] items-center gap-12 px-4 sm:px-6 lg:grid-cols-2">
            <div>
              <span className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
                Version 1 preview
              </span>
              <h1
                className="mt-5 font-bold tracking-tight text-ink"
                style={{
                  fontSize: "clamp(2.5rem, 5vw, 3.5rem)",
                  lineHeight: 1.07,
                }}
              >
                Stop risky spend{" "}
                <span className="text-blue-600">before it&apos;s paid.</span>
              </h1>
              <p className="mt-5 max-w-[68ch] text-base leading-6 text-text-secondary">
                TransactIQ will score every expense, invoice and payment,
                explain why it was flagged, and give reviewers one place to
                decide.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link to="/register">
                  <Button variant="primary" size="lg">
                    Get started
                  </Button>
                </Link>
                <Link to="/login">
                  <Button variant="secondary" size="lg">
                    Log in
                  </Button>
                </Link>
                <a
                  href="#how-it-works"
                  className="inline-flex h-12 items-center gap-1.5 px-3 text-sm font-medium text-blue-700 hover:underline"
                >
                  <span>See how it works</span>
                  <ArrowDown className="h-4 w-4" aria-hidden="true" />
                </a>
              </div>
              <p className="mt-4 text-xs text-text-muted">
                The dashboards in this preview run on demo data.
              </p>
            </div>
            <div>
              <DashboardPreview />
            </div>
          </div>
        </section>

        {/* 2. The problem */}
        <section className="py-16 md:py-24">
          <div className="mx-auto max-w-[1120px] px-4 sm:px-6">
            <h2 className="text-center text-2xl font-semibold text-ink md:text-[32px]">
              Fraud is found weeks too late.
            </h2>
            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {[
                {
                  title: "Manual audits sample, they don't scan",
                  body: "Spreadsheet spot checks catch only a fraction of corporate spend after settlement.",
                },
                {
                  title: "Split and duplicate payments hide in volume",
                  body: "Structured purchases below approval thresholds and repeated invoices blend into daily traffic.",
                },
                {
                  title: "Reviewers lack context to decide quickly",
                  body: "Investigating a single charge means jumping across cards, invoices, and email threads.",
                },
              ].map((card) => (
                <div
                  key={card.title}
                  className="rounded-lg border border-border bg-surface p-6"
                >
                  <h3 className="text-lg font-semibold text-ink">
                    {card.title}
                  </h3>
                  <p className="mt-2 text-sm leading-6 text-text-secondary">
                    {card.body}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 3. How it works */}
        <section
          id="how-it-works"
          className="border-y border-border bg-canvas py-16 md:py-24"
        >
          <div className="mx-auto max-w-[1120px] px-4 sm:px-6">
            <h2 className="text-2xl font-semibold text-ink md:text-[32px]">
              How it works
            </h2>
            <div className="relative mt-10 grid gap-6 md:grid-cols-4">
              {[
                {
                  step: "1",
                  title: "Ingest",
                  badge: <RoadmapBadge />,
                  desc: "Collect card, invoice, claim, and payroll events via API.",
                  Icon: Layers,
                },
                {
                  step: "2",
                  title: "Score",
                  badge: <RoadmapBadge />,
                  desc: "Evaluate deterministic rules and ML risk factors in milliseconds.",
                  Icon: Cpu,
                },
                {
                  step: "3",
                  title: "Decide",
                  badge: <RoadmapBadge />,
                  desc: "Assign APPROVE, REVIEW, or BLOCK with clear reason codes.",
                  Icon: ShieldCheck,
                },
                {
                  step: "4",
                  title: "Review",
                  badge: <DemoPill />,
                  desc: "Inspect flagged spend and record decisions in one queue.",
                  Icon: Eye,
                },
              ].map((item) => (
                <div
                  key={item.step}
                  className="rounded-lg border border-border bg-surface p-5"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex h-10 w-10 items-center justify-center rounded bg-blue-100 text-blue-600">
                      <item.Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    {item.badge}
                  </div>
                  <h3 className="mt-4 text-lg font-semibold text-ink">
                    {item.step}. {item.title}
                  </h3>
                  <p className="mt-1.5 text-sm text-text-secondary">
                    {item.desc}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 4. Features */}
        <section id="features" className="py-16 md:py-24">
          <div className="mx-auto max-w-[1120px] px-4 sm:px-6">
            <h2 className="text-2xl font-semibold text-ink md:text-[32px]">
              Built for calm, accountable review
            </h2>
            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {[
                {
                  title: "Explainable decisions",
                  desc: "Every flagged item lists plain-English rule codes and model factors.",
                  Icon: FileSearch,
                },
                {
                  title: "Hybrid rules and machine learning",
                  desc: "Combine deterministic policy thresholds with behavioural anomaly scores.",
                  badge: <RoadmapBadge />,
                  Icon: Cpu,
                },
                {
                  title: "Review queue",
                  desc: "Focused two-pane workspace to confirm fraud or mark false positives.",
                  badge: <DemoPill />,
                  Icon: CheckCircle2,
                },
                {
                  title: "Multi-tenant by design",
                  desc: "Strict company isolation and role-scoped access across every route.",
                  Icon: Building2,
                },
                {
                  title: "Analytics",
                  desc: "Track flagged spend by category, time series, and top-risk entities.",
                  badge: <DemoPill />,
                  Icon: BarChart3,
                },
                {
                  title: "Built to scale horizontally",
                  desc: "Event-driven pipeline designed for high-throughput spend streams.",
                  badge: <RoadmapBadge />,
                  Icon: Activity,
                },
              ].map((f) => (
                <div
                  key={f.title}
                  className="rounded-lg border border-border bg-surface p-6"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex h-10 w-10 items-center justify-center rounded bg-blue-100 text-blue-600">
                      <f.Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    {f.badge}
                  </div>
                  <h3 className="mt-4 text-lg font-semibold text-ink">
                    {f.title}
                  </h3>
                  <p className="mt-1.5 text-sm leading-6 text-text-secondary">
                    {f.desc}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 5. Use cases */}
        <section
          id="use-cases"
          className="border-y border-border bg-canvas py-16 md:py-24"
        >
          <div className="mx-auto max-w-[1120px] px-4 sm:px-6">
            <h2 className="text-2xl font-semibold text-ink md:text-[32px]">
              Use cases
            </h2>
            <div
              className="mt-6 flex flex-wrap gap-2"
              role="tablist"
              aria-label="Spend channels"
            >
              {USE_CASES.map((u) => (
                <button
                  key={u.id}
                  type="button"
                  role="tab"
                  aria-selected={activeUseCase === u.id}
                  onClick={() => setActiveUseCase(u.id)}
                  className={cn(
                    "h-10 rounded px-4 text-sm font-medium transition-colors",
                    activeUseCase === u.id
                      ? "bg-primary text-primary-foreground"
                      : "border border-border bg-surface text-text-secondary hover:bg-blue-50 hover:text-ink",
                  )}
                >
                  {u.label}
                </button>
              ))}
            </div>
            <div className="mt-6 grid gap-6 md:grid-cols-2" role="tabpanel">
              {currentCase.patterns.map((p) => (
                <div
                  key={p.title}
                  className="rounded-lg border border-border bg-surface p-6"
                >
                  <h3 className="text-lg font-semibold text-ink">{p.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-text-secondary">
                    {p.detail}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 6. Architecture overview */}
        <section className="py-16 md:py-24">
          <div className="mx-auto max-w-[1120px] px-4 sm:px-6">
            <h2 className="text-2xl font-semibold text-ink md:text-[32px]">
              Architecture overview
            </h2>
            <div className="mt-8 overflow-x-auto rounded-lg border border-border bg-surface p-6">
              <svg
                viewBox="0 0 920 140"
                className="mx-auto h-auto w-full min-w-[680px] max-w-[920px]"
                role="img"
                aria-label="Architecture pipeline from Sources through Event log, Scoring, and Decision (Roadmap) to Review dashboard"
              >
                {[
                  { x: 10, label: "Sources", sub: "Roadmap" },
                  { x: 195, label: "Event log", sub: "Roadmap" },
                  { x: 380, label: "Scoring", sub: "Roadmap" },
                  { x: 565, label: "Decision", sub: "Roadmap" },
                  { x: 750, label: "Review dashboard", sub: "Preview (V1)" },
                ].map((node, i) => (
                  <g key={node.label}>
                    <rect
                      x={node.x}
                      y={24}
                      width={155}
                      height={84}
                      rx={10}
                      fill={i === 4 ? "var(--blue-50)" : "var(--surface)"}
                      stroke={i === 4 ? "var(--blue-600)" : "var(--blue-300)"}
                      strokeWidth={1.5}
                    />
                    <text
                      x={node.x + 77}
                      y={58}
                      textAnchor="middle"
                      fill="var(--ink)"
                      fontSize="14"
                      fontWeight="600"
                    >
                      {node.label}
                    </text>
                    <text
                      x={node.x + 77}
                      y={82}
                      textAnchor="middle"
                      fill="var(--blue-700)"
                      fontSize="12"
                    >
                      {node.sub}
                    </text>
                    {i < 4 && (
                      <line
                        x1={node.x + 155}
                        y1={66}
                        x2={node.x + 185}
                        y2={66}
                        stroke="var(--blue-400)"
                        strokeWidth={2}
                      />
                    )}
                  </g>
                ))}
              </svg>
              <p className="mt-4 text-center text-sm text-text-muted">
                Version 1 delivers the dashboard and account foundation; the
                scoring pipeline is next.
              </p>
            </div>
          </div>
        </section>

        {/* 7. Technology */}
        <section className="border-y border-border bg-canvas py-12">
          <div className="mx-auto flex max-w-[1120px] flex-wrap items-center justify-center gap-3 px-4 sm:px-6">
            {[
              "React",
              "FastAPI",
              "PostgreSQL",
              "Redpanda (Roadmap)",
              "Redis (Roadmap)",
              "XGBoost (Roadmap)",
              "Docker",
            ].map((tech) => (
              <span
                key={tech}
                className="rounded-full border border-border bg-surface px-3.5 py-1.5 text-xs font-medium text-text-secondary"
              >
                {tech}
              </span>
            ))}
          </div>
        </section>

        {/* 8. FAQ */}
        <section id="faq" className="py-16 md:py-24">
          <div className="mx-auto max-w-[760px] px-4 sm:px-6">
            <h2 className="text-center text-2xl font-semibold text-ink md:text-[32px]">
              Frequently asked questions
            </h2>
            <div className="mt-8 divide-y divide-border rounded-lg border border-border bg-surface">
              {FAQS.map((item, idx) => {
                const isOpen = openFaq === idx;
                return (
                  <div key={item.q}>
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      onClick={() => setOpenFaq(isOpen ? null : idx)}
                      className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-base font-medium text-ink hover:bg-blue-50/50"
                    >
                      <span>{item.q}</span>
                      <ChevronDown
                        className={cn(
                          "h-4 w-4 shrink-0 text-text-muted transition-transform",
                          isOpen && "rotate-180",
                        )}
                        aria-hidden="true"
                      />
                    </button>
                    {isOpen && (
                      <p className="px-5 pb-4 text-sm leading-6 text-text-secondary">
                        {item.a}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* 9. Closing CTA */}
        <section className="bg-blue-50 py-16 md:py-20">
          <div className="mx-auto max-w-[1120px] px-4 text-center sm:px-6">
            <h2 className="text-2xl font-semibold text-ink md:text-[32px]">
              See the review workflow on demo data.
            </h2>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Link to="/register">
                <Button variant="primary" size="lg">
                  Create your account
                </Button>
              </Link>
              <Link to="/login">
                <Button variant="secondary" size="lg">
                  Log in
                </Button>
              </Link>
            </div>
          </div>
        </section>
      </main>

      {/* 10. Footer */}
      <footer className="border-t border-border bg-surface py-12">
        <div className="mx-auto grid max-w-[1120px] gap-8 px-4 sm:px-6 md:grid-cols-4">
          <div>
            <Logo variant="full" height={28} />
            <p className="mt-3 text-sm text-text-secondary">
              Corporate spend anomaly detection and review foundation.
            </p>
          </div>
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
              Product
            </h3>
            <ul className="mt-3 space-y-2 text-sm text-text-secondary">
              <li>
                <a href="#how-it-works" className="hover:text-ink">
                  How it works
                </a>
              </li>
              <li>
                <a href="#features" className="hover:text-ink">
                  Features
                </a>
              </li>
              <li>
                <a href="#use-cases" className="hover:text-ink">
                  Use cases
                </a>
              </li>
            </ul>
          </div>
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
              Account
            </h3>
            <ul className="mt-3 space-y-2 text-sm text-text-secondary">
              <li>
                <Link to="/login" className="hover:text-ink">
                  Log in
                </Link>
              </li>
              <li>
                <Link to="/register" className="hover:text-ink">
                  Create account
                </Link>
              </li>
              <li>
                <a
                  href="mailto:demo@transactiq.local?subject=TransactIQ%20Demo%20Request"
                  className="hover:text-ink"
                >
                  Request a demo
                </a>
              </li>
            </ul>
          </div>
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
              Roadmap
            </h3>
            <ul className="mt-3 space-y-2 text-sm text-text-secondary">
              <li>Live ingestion (V2)</li>
              <li>Rules &amp; ML scoring (V2)</li>
              <li>Receipt analysis (V3)</li>
            </ul>
          </div>
        </div>
        <div className="mx-auto mt-10 flex max-w-[1120px] flex-wrap items-center justify-between gap-2 border-t border-border px-4 pt-6 text-xs text-text-muted sm:px-6">
          <span>© {new Date().getFullYear()} TransactIQ</span>
          <span>Dashboards in this preview use demo data.</span>
        </div>
      </footer>
    </div>
  );
}
