import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";

import { normalizeApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { safeNext } from "@/auth/safeNext";
import { Banner } from "@/components/feedback/Banner";
import { Button } from "@/components/ui/Button";
import { Input, PasswordInput } from "@/components/ui/Input";
import { AuthLayout } from "@/pages/public/AuthLayout";

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});

export function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const reason = searchParams.get("reason");
  const nextRaw = searchParams.get("next");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const parsed = loginSchema.safeParse({ email, password });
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
      const user = await login(parsed.data);
      const fallback =
        user.role === "platform_owner"
          ? "/platform"
          : user.role === "org_admin" || user.role === "finance_user"
            ? "/app"
            : "/app/profile";
      navigate(safeNext(nextRaw, fallback), { replace: true });
    } catch (err) {
      const apiErr = normalizeApiError(err);
      setFormError(apiErr.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout>
      <h1 className="text-2xl font-semibold text-ink">Welcome back</h1>
      <p className="mt-1 text-sm text-text-secondary">
        Sign in to your TransactIQ workspace.
      </p>

      {reason === "expired" && (
        <div className="mt-4">
          <Banner variant="warning" className="rounded border">
            Session expired — please log in again.
          </Banner>
        </div>
      )}
      {reason === "reset" && (
        <div className="mt-4">
          <Banner variant="info" className="rounded border">
            Password updated — log in with your new password.
          </Banner>
        </div>
      )}
      {reason === "verify" && (
        <div className="mt-4">
          <Banner variant="info" className="rounded border">
            Check your email to verify your account.
          </Banner>
        </div>
      )}

      {formError && (
        <div className="mt-4">
          <Banner variant="error" className="rounded border">
            {formError}
          </Banner>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
        <Input
          label="Email"
          type="email"
          requiredLabel
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
          autoComplete="email"
        />
        <PasswordInput
          label="Password"
          requiredLabel
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
          autoComplete="current-password"
        />

        <div className="flex justify-end">
          <Link
            to="/forgot-password"
            className="text-sm font-medium text-blue-700 hover:underline"
          >
            Forgot password?
          </Link>
        </div>

        <Button
          type="submit"
          variant="primary"
          size="lg"
          loading={loading}
          className="w-full"
        >
          Log in
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-text-secondary">
        New here?{" "}
        <Link
          to="/register"
          className="font-medium text-blue-700 hover:underline"
        >
          Create an account
        </Link>
      </p>
    </AuthLayout>
  );
}
