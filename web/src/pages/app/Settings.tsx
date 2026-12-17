import { useEffect, useState, type FormEvent } from "react";

import { normalizeApiError } from "@/api/errors";
import {
  useCompanyLicense,
  useCompanySettings,
  useUpdateCompanySettings,
} from "@/api/hooks/useCompany";
import { useAuth } from "@/auth/AuthProvider";
import { Banner } from "@/components/feedback/Banner";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Skeleton } from "@/components/feedback/Skeleton";
import { useToast } from "@/components/feedback/Toast";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";

const TIMEZONES = [
  "Asia/Kolkata",
  "UTC",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
  "Asia/Singapore",
  "Asia/Dubai",
];

export function Settings() {
  const { user } = useAuth();
  const { push } = useToast();
  const isOrgAdmin = user?.role === "org_admin";
  const canViewLicense =
    user?.role === "org_admin" || user?.role === "finance_user";

  const settings = useCompanySettings();
  const license = useCompanyLicense(canViewLicense);
  const updateMutation = useUpdateCompanySettings();

  const [approvalLimit, setApprovalLimit] = useState("10000.00");
  const [reviewThreshold, setReviewThreshold] = useState("0.45");
  const [blockThreshold, setBlockThreshold] = useState("0.80");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (settings.data) {
      setApprovalLimit(settings.data.approval_limit);
      setReviewThreshold(String(settings.data.review_threshold));
      setBlockThreshold(String(settings.data.block_threshold));
      setTimezone(settings.data.timezone);
    }
  }, [settings.data]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const rev = Number(reviewThreshold);
    const blk = Number(blockThreshold);
    const lim = Number(approvalLimit);
    if (!(lim > 0)) {
      setFormError("Approval limit must be greater than zero.");
      return;
    }
    if (!(rev > 0 && rev < blk && blk <= 1)) {
      setFormError("Thresholds must satisfy 0 < review < block <= 1.");
      return;
    }

    try {
      await updateMutation.mutateAsync({
        approval_limit: approvalLimit,
        review_threshold: rev,
        block_threshold: blk,
        timezone,
      });
      push("Settings saved", "success");
    } catch (err) {
      setFormError(normalizeApiError(err).message);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Company approval limits, risk thresholds, and timezone."
      />

      {!isOrgAdmin && (
        <Banner variant="info" className="max-w-[640px] rounded-lg border">
          Only admins can change settings.
        </Banner>
      )}

      <div className="max-w-[640px] rounded-lg border border-border bg-surface p-6">
        {settings.isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : settings.error ? (
          <ErrorState
            message={settings.error.message}
            onRetry={() => settings.refetch()}
          />
        ) : (
          <form onSubmit={handleSubmit} className="space-y-5">
            {formError && (
              <Banner variant="error" className="rounded border">
                {formError}
              </Banner>
            )}

            <Input
              label="Approval limit (INR)"
              type="number"
              step="0.01"
              min="1"
              disabled={!isOrgAdmin}
              value={approvalLimit}
              onChange={(e) => setApprovalLimit(e.target.value)}
            />

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Input
                label="Review threshold"
                type="number"
                step="0.01"
                min="0.01"
                max="0.99"
                disabled={!isOrgAdmin}
                value={reviewThreshold}
                onChange={(e) => setReviewThreshold(e.target.value)}
              />
              <Input
                label="Block threshold"
                type="number"
                step="0.01"
                min="0.02"
                max="1.00"
                disabled={!isOrgAdmin}
                value={blockThreshold}
                onChange={(e) => setBlockThreshold(e.target.value)}
              />
            </div>
            <p className="-mt-2 text-xs text-text-muted">
              Scores at or above the review threshold go to review; at or above
              the block threshold are blocked.
            </p>

            <div className="flex flex-col gap-1.5">
              <span className="text-sm font-medium text-ink">
                Company timezone
              </span>
              <Select
                ariaLabel="Company timezone"
                value={timezone}
                onValueChange={setTimezone}
                disabled={!isOrgAdmin}
                options={TIMEZONES.map((tz) => ({ value: tz, label: tz }))}
              />
            </div>

            {isOrgAdmin && (
              <Button
                type="submit"
                variant="primary"
                loading={updateMutation.isPending}
              >
                Save settings
              </Button>
            )}
          </form>
        )}
      </div>

      {canViewLicense && license.data && (
        <div className="max-w-[640px] rounded-lg border border-border bg-surface p-6">
          <h2 className="text-base font-semibold text-ink">Company licence</h2>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <dt className="text-text-muted">Plan</dt>
            <dd className="mono font-medium text-ink">
              {license.data.plan_name}
            </dd>
            <dt className="text-text-muted">Status</dt>
            <dd className="capitalize font-medium text-ink">
              {license.data.status}
            </dd>
          </dl>
        </div>
      )}
    </div>
  );
}
