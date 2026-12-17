import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { z } from "zod";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import { Banner } from "@/components/feedback/Banner";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { AuthLayout } from "@/pages/public/AuthLayout";

const schema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
});

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [submitted, setSubmitted] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const parsed = schema.safeParse({ email });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message);
      return;
    }
    setError(undefined);
    setLoading(true);
    try {
      const { error: apiErr } = await api.POST("/v1/auth/forgot-password", {
        body: parsed.data,
      });
      if (apiErr) throw normalizeApiError(apiErr);
      setSubmitted(true);
    } catch {
      setSubmitted(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout>
      <h1 className="text-2xl font-semibold text-ink">Reset your password</h1>
      {submitted ? (
        <div className="mt-4 space-y-5">
          <Banner variant="info" className="rounded border">
            If an account exists for that email, we&apos;ve sent a reset link.
          </Banner>
          <Link to="/login" className="block">
            <Button variant="secondary" size="lg" className="w-full">
              Back to log in
            </Button>
          </Link>
        </div>
      ) : (
        <>
          <p className="mt-1 text-sm text-text-secondary">
            Enter your work email and we will send a password reset link.
          </p>
          <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
            <Input
              label="Email"
              type="email"
              requiredLabel
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={error}
              autoComplete="email"
            />
            <Button
              type="submit"
              variant="primary"
              size="lg"
              loading={loading}
              className="w-full"
            >
              Send reset link
            </Button>
          </form>
          <p className="mt-6 text-center text-sm text-text-secondary">
            <Link
              to="/login"
              className="font-medium text-blue-700 hover:underline"
            >
              Back to log in
            </Link>
          </p>
        </>
      )}
    </AuthLayout>
  );
}
