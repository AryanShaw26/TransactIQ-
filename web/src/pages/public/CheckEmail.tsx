import { useState } from "react";
import { Link } from "react-router-dom";
import { Mail } from "lucide-react";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { useToast } from "@/components/feedback/Toast";
import { Button } from "@/components/ui/Button";
import { env } from "@/lib/env";
import { AuthLayout } from "@/pages/public/AuthLayout";

export function CheckEmail() {
  const { status } = useAuth();
  const { push } = useToast();
  const [resending, setResending] = useState(false);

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

  return (
    <AuthLayout>
      <div className="flex flex-col items-center text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-blue-100 text-blue-600">
          <Mail className="h-6 w-6" aria-hidden="true" />
        </div>
        <h1 className="mt-4 text-2xl font-semibold text-ink">
          Check your email
        </h1>
        <p className="mt-2 text-sm text-text-secondary">
          We sent a verification link to your work email address. Open the link
          to verify your account.
        </p>

        {status === "authenticated" && (
          <Button
            variant="primary"
            size="lg"
            loading={resending}
            onClick={handleResend}
            className="mt-6 w-full"
          >
            Resend email
          </Button>
        )}

        {env.isDev && (
          <a
            href="http://localhost:8025"
            target="_blank"
            rel="noreferrer"
            className="mt-4 text-sm font-medium text-blue-700 hover:underline"
          >
            Open Mailpit (development)
          </a>
        )}

        <Link
          to="/login"
          className="mt-4 text-sm text-text-secondary hover:text-ink"
        >
          Back to log in
        </Link>
      </div>
    </AuthLayout>
  );
}
