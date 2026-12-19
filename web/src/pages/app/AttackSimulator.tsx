import { useState } from "react";
import { Copy, Flame, Globe, Split, Zap } from "lucide-react";

import { normalizeApiError } from "@/api/errors";
import { useControlStream, useTriggerAttack, type AttackType } from "@/api/hooks/useDemo";
import { useAuth } from "@/auth/AuthProvider";
import { Banner } from "@/components/feedback/Banner";
import { useToast } from "@/components/feedback/Toast";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";

const ATTACKS: { type: AttackType; title: string; desc: string; Icon: typeof Split }[] = [
  {
    type: "split",
    title: "Split purchase",
    desc: "Emit rapid card charges just below the company approval limit to the same vendor.",
    Icon: Split,
  },
  {
    type: "duplicate",
    title: "Duplicate invoice",
    desc: "Submit matching vendor invoice numbers and amounts across separate batches.",
    Icon: Copy,
  },
  {
    type: "travel",
    title: "Impossible travel",
    desc: "Simulate in-person card spend in two distant countries within minutes.",
    Icon: Globe,
  },
  {
    type: "burst",
    title: "Burst",
    desc: "Generate a sudden velocity spike across categories from a single employee card.",
    Icon: Zap,
  },
];

export function AttackSimulator() {
  const { user } = useAuth();
  const { push } = useToast();
  const isAdmin = user?.role === "org_admin";

  const [rate, setRate] = useState(500);
  const [fraudRate, setFraudRate] = useState("0.05");
  const [running, setRunning] = useState(false);

  const attackMutation = useTriggerAttack();
  const streamMutation = useControlStream();

  const handleAttack = async (type: AttackType) => {
    try {
      const res = await attackMutation.mutateAsync(type);
      push(`Simulated ${res.sent} events for ${res.employee_id} (${res.attack_type}).`, "success");
    } catch (err) {
      push(normalizeApiError(err).message, "error");
    }
  };

  const handleStream = async (action: "start" | "stop") => {
    const parsedFraud = Math.min(1, Math.max(0, Number(fraudRate) || 0.05));
    try {
      const res = await streamMutation.mutateAsync({
        action,
        rate,
        fraud_rate: parsedFraud,
      });
      setRunning(res.running);
      push(res.running ? `Simulated stream started at ${res.rate} events/s.` : "Simulated stream stopped.", "info");
    } catch (err) {
      push(normalizeApiError(err).message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Attack Simulator"
        description="Trigger simulated fraud patterns into the live ingestion pipeline. Traffic generated here is simulated."
        actions={
          <span className="rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
            Simulated traffic
          </span>
        }
      />

      {!isAdmin && (
        <Banner variant="info" className="rounded-lg border">
          Only Organization Admins can run attack simulations. Controls are disabled for your role.
        </Banner>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        {ATTACKS.map((a) => (
          <div key={a.type} className="rounded-lg border border-border bg-surface p-6">
            <div className="flex items-start justify-between gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded bg-blue-100 text-blue-600">
                <a.Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <span className="text-xs font-medium text-text-muted">Simulated scenario</span>
            </div>
            <h2 className="mt-4 text-lg font-semibold text-ink">{a.title}</h2>
            <p className="mt-1 text-sm text-text-secondary">{a.desc}</p>
            <div className="mt-5">
              <Button
                variant="secondary"
                disabled={!isAdmin || attackMutation.isPending}
                loading={attackMutation.isPending && attackMutation.variables === a.type}
                onClick={() => handleAttack(a.type)}
              >
                Run attack
              </Button>
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-border bg-surface p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Flame className="h-5 w-5 text-blue-600" aria-hidden="true" />
            <div>
              <h2 className="text-base font-semibold text-ink">Continuous stream rate</h2>
              <p className="text-xs text-text-muted">
                {running ? "Stream running (simulated traffic)" : "Stream stopped"}
              </p>
            </div>
          </div>
          <span className="mono text-sm font-medium text-ink">{rate} events/s</span>
        </div>

        <input
          type="range"
          min={50}
          max={2000}
          step={50}
          value={rate}
          onChange={(e) => setRate(Number(e.target.value))}
          disabled={!isAdmin}
          aria-label="Stream rate in events per second"
          className="mt-4 w-full accent-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
        />

        <div className="mt-4 flex flex-wrap items-end gap-4">
          <div className="w-40">
            <Input
              label="Fraud rate (0–1)"
              type="number"
              step="0.01"
              min="0"
              max="1"
              disabled={!isAdmin}
              value={fraudRate}
              onChange={(e) => setFraudRate(e.target.value)}
            />
          </div>
          <Button
            variant="primary"
            disabled={!isAdmin || streamMutation.isPending}
            onClick={() => handleStream("start")}
          >
            Start stream
          </Button>
          <Button
            variant="secondary"
            disabled={!isAdmin || !running || streamMutation.isPending}
            onClick={() => handleStream("stop")}
          >
            Stop
          </Button>
        </div>
      </div>
    </div>
  );
}
