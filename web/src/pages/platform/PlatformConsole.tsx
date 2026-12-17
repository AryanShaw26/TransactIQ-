import { useState } from "react";

import { normalizeApiError } from "@/api/errors";
import {
  usePlatformCompanies,
  usePlatformLicenses,
  useReactivateLicense,
  useRevokeLicense,
} from "@/api/hooks/usePlatform";
import { DataTable, type Column } from "@/components/data/DataTable";
import { ConfirmDialog } from "@/components/feedback/ConfirmDialog";
import { useToast } from "@/components/feedback/Toast";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { dateTime } from "@/lib/format";

export function PlatformConsole() {
  const { push } = useToast();
  const companies = usePlatformCompanies();
  const licenses = usePlatformLicenses();
  const revokeMutation = useRevokeLicense();
  const reactivateMutation = useReactivateLicense();

  const [pendingRevoke, setPendingRevoke] = useState<string | null>(null);

  const handleRevoke = async () => {
    if (!pendingRevoke) return;
    const cid = pendingRevoke;
    setPendingRevoke(null);
    try {
      await revokeMutation.mutateAsync({
        companyId: cid,
        note: "Revoked by Platform Owner",
      });
      push(`Licence revoked for ${cid}`, "success");
    } catch (err) {
      push(normalizeApiError(err).message, "error");
    }
  };

  const handleReactivate = async (cid: string) => {
    try {
      await reactivateMutation.mutateAsync(cid);
      push(`Licence reactivated for ${cid}`, "success");
    } catch (err) {
      push(normalizeApiError(err).message, "error");
    }
  };

  type CompanyRow = NonNullable<typeof companies.data>["items"][number];
  const companyCols: Column<CompanyRow>[] = [
    {
      key: "id",
      header: "Company ID",
      render: (r) => (
        <span className="mono text-xs font-medium">{r.company_id}</span>
      ),
    },
    { key: "name", header: "Name", render: (r) => r.name },
    {
      key: "users",
      header: "Users",
      align: "right",
      render: (r) => r.user_count,
    },
    {
      key: "plan",
      header: "Plan",
      render: (r) => <span className="mono text-xs">{r.plan_name ?? "—"}</span>,
    },
    {
      key: "status",
      header: "Licence status",
      render: (r) => (
        <span
          className={cn(
            "inline-flex h-6 items-center rounded-full px-2.5 text-xs font-semibold capitalize",
            r.license_status === "active"
              ? "bg-approve-bg text-approve-fg"
              : "bg-block-bg text-block-fg",
          )}
        >
          {r.license_status ?? "none"}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (r) =>
        r.license_status === "active" ? (
          <Button
            variant="destructive"
            size="sm"
            onClick={() => setPendingRevoke(r.company_id)}
          >
            Revoke
          </Button>
        ) : (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => handleReactivate(r.company_id)}
          >
            Reactivate
          </Button>
        ),
    },
  ];

  type LicenseRow = NonNullable<typeof licenses.data>["items"][number];
  const licenseCols: Column<LicenseRow>[] = [
    {
      key: "company",
      header: "Company",
      render: (r) => `${r.company_name} (${r.company_id})`,
    },
    {
      key: "plan",
      header: "Plan",
      render: (r) => <span className="mono text-xs">{r.plan_name}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (r) => <span className="capitalize font-medium">{r.status}</span>,
    },
    { key: "issued", header: "Issued", render: (r) => dateTime(r.issued_at) },
    {
      key: "revoked",
      header: "Revoked",
      render: (r) => (r.revoked_at ? dateTime(r.revoked_at) : "—"),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Owner Console"
        description="Inspect registered companies and manage organisation licences."
      />

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-ink">Companies</h2>
        <DataTable
          rows={companies.data?.items ?? []}
          columns={companyCols}
          rowKey={(r) => r.company_id}
          loading={companies.isLoading}
          error={companies.error ? { message: companies.error.message } : null}
          onRetry={() => companies.refetch()}
          emptyTitle="No companies registered"
          emptyDescription="Companies will appear here once registered."
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-ink">Licence directory</h2>
        <DataTable
          rows={licenses.data?.items ?? []}
          columns={licenseCols}
          rowKey={(r) => r.license_id}
          loading={licenses.isLoading}
          error={licenses.error ? { message: licenses.error.message } : null}
          onRetry={() => licenses.refetch()}
          emptyTitle="No licences"
          emptyDescription="No licence records found."
        />
      </section>

      <ConfirmDialog
        open={pendingRevoke !== null}
        onOpenChange={(o) => !o && setPendingRevoke(null)}
        title="Revoke company licence?"
        description={`Users in ${pendingRevoke ?? ""} will be blocked from accessing organisation endpoints until reactivated. Company data is retained.`}
        confirmLabel="Revoke licence"
        onConfirm={handleRevoke}
        loading={revokeMutation.isPending}
      />
    </div>
  );
}
