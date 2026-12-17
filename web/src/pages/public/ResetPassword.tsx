import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";

import { api } from "@/api/client";
import { mapFieldErrors, normalizeApiError } from "@/api/errors";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Button } from "@/components/ui/Button";
import { PasswordInput } from "@/components/ui/Input";
import { AuthLayout } from "@/pages/public/AuthLayout";

const schema = z
  .object({
    password: z
      .string()
      .min(10, "Use at least 10 characters.")
      .max(128, "Use 128 characters or fewer."),
    confirm: z.string().min(1, "Confirm your new password."),
  })
  .refine((d) => d.password === d.confirm, {
    message: "Passwords do not match.",
    path: ["confirm"],
  });

export function ResetPassword() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [token] = useState(() => searchParams.get("token") ?? "");

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [tokenError, setTokenError] = useState<string | null>(
    token ? null : "Missing reset token.",
  );
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (window.location.search.includes("token=")) {
      window.history.replaceState(null, "", "/reset-password");
    }
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const parsed = schema.safeParse({ password, confirm });
    if (!parsed.success) {
      const fieldErrs: Record<string, string> = {};
      for (const issue of parsed.error.issues) {
        const k = String(issue.path[0]);
        if (!fieldErrs[k]) fieldErrs[k] = issue.message;
      }
      setErrors(fieldErrs);
      return;
    }

    setErrors({});
    setLoading(true);
    try {
      const { error } = await api.POST("/v1/auth/reset-password", {
        body: { token, new_password: parsed.data.password },
      });
      if (error) throw normalizeApiError(error);
      navigate("/login?reason=reset", { replace: true });
    } catch (err) {
      const apiErr = normalizeApiError(err);
      const mapped = mapFieldErrors(apiErr);
      if (mapped.new_password) {
        setErrors({ password: mapped.new_password });
      } else {
        setTokenError(apiErr.message);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout>
      <h1 className="text-2xl font-semibold text-ink">Choose a new password</h1>
      {tokenError ? (
        <div className="mt-6 space-y-4">
          <ErrorState title="Link invalid or expired" message={tokenError} />
          <Link to="/forgot-password" className="block">
            <Button variant="primary" size="lg" className="w-full">
              Request a new link
            </Button>
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
          <PasswordInput
            label="New password"
            requiredLabel
            showStrength
            helperText="At least 10 characters"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={errors.password}
            autoComplete="new-password"
          />
          <PasswordInput
            label="Confirm new password"
            requiredLabel
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            error={errors.confirm}
            autoComplete="new-password"
          />
          <Button
            type="submit"
            variant="primary"
            size="lg"
            loading={loading}
            className="w-full"
          >
            Update password
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
