import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, Loader2 } from "lucide-react";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { ErrorState } from "@/components/feedback/ErrorState";
import { useToast } from "@/components/feedback/Toast";
import { Button } from "@/components/ui/Button";
import { AuthLayout } from "@/pages/public/AuthLayout";

export function VerifyEmail() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const { status: authStatus, refreshMe } = useAuth();
  const { push } = useToast();

  const [state, setState] = useState<"verifying" | "verified" | "error">(
    token ? "verifying" : "error",
  );
  const [message, setMessage] = useState(
    token ? "" : "This verification link is invalid or missing.",
  );
  const [resending, setResending] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true;
    api.POST("/v1/auth/verify-email", { body: { token } }).then(({ error }) => {
      if (!active) return;
      if (error) {
        const apiErr = normalizeApiError(error);
        setState("error");
        setMessage(apiErr.message);
      } else {
        setState("verified");
        refreshMe();
      }
    });
    return () => {
      active = false;
    };
  }, [token, refreshMe]);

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
      {state === "verifying" && (
        <div className="flex flex-col items-center py-6 text-center">
          <Loader2
            className="h-8 w-8 animate-spin text-blue-600"
            aria-hidden="true"
          />
          <h1 className="mt-4 text-xl font-semibold text-ink">
            Verifying your email…
          </h1>
        </div>
      )}

      {state === "verified" && (
        <div className="flex flex-col items-center py-4 text-center">
          <CheckCircle2
            className="h-10 w-10 text-approve-fg"
            aria-hidden="true"
          />
          <h1 className="mt-4 text-2xl font-semibold text-ink">
            Email verified
          </h1>
          <p className="mt-2 text-sm text-text-secondary">
            Your account email has been confirmed.
          </p>
          <Link
            to={authStatus === "authenticated" ? "/app" : "/login"}
            className="mt-6 w-full"
          >
            <Button variant="primary" size="lg" className="w-full">
              Continue
            </Button>
          </Link>
        </div>
      )}

      {state === "error" && (
        <div className="space-y-4">
          <ErrorState title="Link invalid or expired" message={message} />
          {authStatus === "authenticated" ? (
            <Button
              variant="primary"
              size="lg"
              loading={resending}
              onClick={handleResend}
              className="w-full"
            >
              Resend verification email
            </Button>
          ) : (
            <Link to="/login" className="block">
              <Button variant="secondary" size="lg" className="w-full">
                Back to log in
              </Button>
            </Link>
          )}
        </div>
      )}
    </AuthLayout>
  );
}
