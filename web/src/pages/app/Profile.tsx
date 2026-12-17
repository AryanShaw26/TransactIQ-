import { useState, type FormEvent } from "react";

import { api, setAccessToken } from "@/api/client";
import { mapFieldErrors, normalizeApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { Banner } from "@/components/feedback/Banner";
import { useToast } from "@/components/feedback/Toast";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { Input, PasswordInput } from "@/components/ui/Input";

export function Profile() {
  const { user, refreshMe, logout } = useAuth();
  const { push } = useToast();

  const [name, setName] = useState(user?.name ?? "");
  const [savingName, setSavingName] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwErrors, setPwErrors] = useState<Record<string, string>>({});
  const [pwBanner, setPwBanner] = useState<string | null>(null);
  const [changingPw, setChangingPw] = useState(false);
  const [resending, setResending] = useState(false);

  if (!user) return null;

  const handleSaveName = async (e: FormEvent) => {
    e.preventDefault();
    if (name.trim().length < 2) {
      push("Name must be at least 2 characters.", "error");
      return;
    }
    setSavingName(true);
    try {
      const { error } = await api.PATCH("/v1/auth/me", {
        body: { name: name.trim() },
      });
      if (error) throw normalizeApiError(error);
      await refreshMe();
      push("Profile updated.", "success");
    } catch (err) {
      push(normalizeApiError(err).message, "error");
    } finally {
      setSavingName(false);
    }
  };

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

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwBanner(null);
    const errs: Record<string, string> = {};
    if (!currentPassword)
      errs.current_password = "Enter your current password.";
    if (newPassword.length < 10)
      errs.new_password = "Use at least 10 characters.";
    if (newPassword !== confirmPassword)
      errs.confirm = "Passwords do not match.";
    if (Object.keys(errs).length > 0) {
      setPwErrors(errs);
      return;
    }

    setPwErrors({});
    setChangingPw(true);
    try {
      const { data, error } = await api.POST("/v1/auth/change-password", {
        body: { current_password: currentPassword, new_password: newPassword },
      });
      if (error) throw normalizeApiError(error);
      setAccessToken(data.access_token);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      push("Password changed. Other sessions were signed out.", "success");
    } catch (err) {
      const apiErr = normalizeApiError(err);
      const mapped = mapFieldErrors(apiErr);
      if (Object.keys(mapped).length > 0) setPwErrors(mapped);
      else setPwBanner(apiErr.message);
    } finally {
      setChangingPw(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Profile"
        description="Manage your personal details and password."
      />

      <div className="max-w-[640px] space-y-6">
        <div className="rounded-lg border border-border bg-surface p-6">
          <form onSubmit={handleSaveName} className="space-y-4">
            <Input
              label="Full name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />

            <div className="flex flex-col gap-1.5">
              <span className="text-sm font-medium text-ink">Email</span>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-canvas px-3 py-2 text-sm">
                <span>{user.email}</span>
                <div className="flex items-center gap-2">
                  <span
                    className={
                      user.email_verified
                        ? "rounded-full bg-approve-bg px-2.5 py-0.5 text-xs font-semibold text-approve-fg"
                        : "rounded-full bg-review-bg px-2.5 py-0.5 text-xs font-semibold text-review-fg"
                    }
                  >
                    {user.email_verified ? "Verified" : "Unverified"}
                  </span>
                  {!user.email_verified && (
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={resending}
                      onClick={handleResend}
                    >
                      Resend verification
                    </Button>
                  )}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <span className="text-xs font-medium text-text-muted">
                  Company
                </span>
                <span className="text-sm font-medium text-ink">
                  {user.company ? user.company.name : "Platform"}
                </span>
              </div>
              <div className="flex flex-col gap-1">
                <span className="text-xs font-medium text-text-muted">
                  Role
                </span>
                <span className="mono inline-flex w-fit rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-semibold text-blue-700">
                  {user.role}
                </span>
              </div>
            </div>

            <Button type="submit" variant="primary" loading={savingName}>
              Save profile
            </Button>
          </form>
        </div>

        <div className="rounded-lg border border-border bg-surface p-6">
          <h2 className="text-lg font-semibold text-ink">Change password</h2>
          {pwBanner && (
            <Banner variant="error" className="mt-3 rounded border">
              {pwBanner}
            </Banner>
          )}
          <form onSubmit={handleChangePassword} className="mt-4 space-y-4">
            <PasswordInput
              label="Current password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              error={pwErrors.current_password}
              autoComplete="current-password"
            />
            <PasswordInput
              label="New password"
              showStrength
              helperText="At least 10 characters"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              error={pwErrors.new_password}
              autoComplete="new-password"
            />
            <PasswordInput
              label="Confirm new password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              error={pwErrors.confirm}
              autoComplete="new-password"
            />
            <Button type="submit" variant="primary" loading={changingPw}>
              Update password
            </Button>
          </form>
        </div>

        <div className="flex justify-start">
          <Button variant="secondary" onClick={logout}>
            Log out
          </Button>
        </div>
      </div>
    </div>
  );
}
