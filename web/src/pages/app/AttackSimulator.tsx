import { Copy, Flame, Globe, Split, Zap } from "lucide-react";

import { RoadmapBadge } from "@/components/feedback/RoadmapBadge";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";

const ATTACKS = [
  {
    title: "Split purchase",
    desc: "Emit rapid card charges just below the company approval limit to the same vendor.",
    Icon: Split,
  },
  {
    title: "Duplicate invoice",
    desc: "Submit matching vendor invoice numbers and amounts across separate batches.",
    Icon: Copy,
  },
  {
    title: "Impossible travel",
    desc: "Simulate in-person card spend in two distant countries within minutes.",
    Icon: Globe,
  },
  {
    title: "Burst",
    desc: "Generate a sudden velocity spike across categories from a single employee card.",
    Icon: Zap,
  },
];

export function AttackSimulator() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Attack Simulator"
        description="Trigger realistic fraud patterns and watch them appear in the Review Queue. Available in Version 2."
        actions={<RoadmapBadge label="Roadmap · Version 2" />}
      />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        {ATTACKS.map((a) => (
          <div
            key={a.title}
            className="rounded-lg border border-border bg-surface p-6"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded bg-blue-100 text-blue-600">
                <a.Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <span className="text-xs font-medium text-text-muted">
                Available in Version 2
              </span>
            </div>
            <h2 className="mt-4 text-lg font-semibold text-ink">{a.title}</h2>
            <p className="mt-1 text-sm text-text-secondary">{a.desc}</p>
            <div className="mt-5">
              <Button variant="secondary" disabled aria-disabled="true">
                Run attack
              </Button>
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-border bg-surface p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Flame className="h-5 w-5 text-text-muted" aria-hidden="true" />
            <div>
              <h2 className="text-base font-semibold text-ink">
                Continuous stream rate
              </h2>
              <p className="text-xs text-text-muted">Available in Version 2</p>
            </div>
          </div>
          <span className="mono text-sm font-medium text-text-muted">
            500 events/s
          </span>
        </div>

        <input
          type="range"
          min={50}
          max={2000}
          step={50}
          defaultValue={500}
          disabled
          aria-disabled="true"
          aria-label="Stream rate in events per second"
          className="mt-4 w-full cursor-not-allowed accent-blue-600 opacity-60"
        />

        <div className="mt-4 flex gap-3">
          <Button variant="primary" disabled aria-disabled="true">
            Start stream
          </Button>
          <Button variant="secondary" disabled aria-disabled="true">
            Stop
          </Button>
        </div>
      </div>
    </div>
  );
}
