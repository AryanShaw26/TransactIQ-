import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";

import { mapFieldErrors, normalizeApiError } from "@/api/errors";
import { useAuth } from "@/auth/AuthProvider";
import { Banner } from "@/components/feedback/Banner";
import { Button } from "@/components/ui/Button";
import { Input, PasswordInput } from "@/components/ui/Input";
import { AuthLayout } from "@/pages/public/AuthLayout";

const registerSchema = z.object({
  name: z
    .string()
    .trim()
    .min(2, "Enter at least 2 characters.")
    .max(80, "Use 80 characters or fewer."),
  email: z.string().trim().email("Enter a valid work email."),
  company_name: z
    .string()
    .trim()
    .min(2, "Enter at least 2 characters.")
    .max(120, "Use 120 characters or fewer."),
  password: z
    .string()
    .min(10, "Use at least 10 characters.")
    .max(128, "Use 128 characters or fewer."),
});

export function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const validateField = (
    field: keyof typeof registerSchema.shape,
    value: string,
  ) => {
    const res = registerSchema.shape[field].safeParse(value);
    setErrors((prev) => {
      const next = { ...prev };
      if (res.success) delete next[field];
      else next[field] = res.error.issues[0]?.message ?? "Invalid value.";
      return next;
    });
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const parsed = registerSchema.safeParse({
      name,
      email,
      company_name: companyName,
      password,
    });
    if (!parsed.success) {
      const fieldErrs: Record<string, string> = {};
      for (const issue of parsed.error.issues) {
        const k = String(issue.path[0]);
        if (!fieldErrs[k]) fieldErrs[k] = issue.message;
      }
      setErrors(fieldErrs);
      return;
    }

    setLoading(true);
    try {
      await register(parsed.data);
      navigate("/app", { replace: true });
    } catch (err) {
      const apiErr = normalizeApiError(err);
      const mapped = mapFieldErrors(apiErr);
      if (Object.keys(mapped).length > 0) setErrors(mapped);
      else setFormError(apiErr.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout>
      <h1 className="text-2xl font-semibold text-ink">Create your account</h1>
      <p className="mt-1 text-sm text-text-secondary">
        Start reviewing corporate spend on demo data.
      </p>

      {formError && (
        <div className="mt-4">
          <Banner variant="error" className="rounded border">
            {formError}
          </Banner>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
        <Input
          label="Full name"
          requiredLabel
          value={name}
          onChange={(e) => setName(e.target.value)}
          onBlur={() => validateField("name", name)}
          error={errors.name}
          autoComplete="name"
        />
        <Input
          label="Work email"
          type="email"
          requiredLabel
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          onBlur={() => validateField("email", email)}
          error={errors.email}
          autoComplete="email"
        />
        <Input
          label="Company name"
          requiredLabel
          value={companyName}
          onChange={(e) => setCompanyName(e.target.value)}
          onBlur={() => validateField("company_name", companyName)}
          error={errors.company_name}
          autoComplete="organization"
        />
        <PasswordInput
          label="Password"
          requiredLabel
          showStrength
          helperText="At least 10 characters"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          onBlur={() => validateField("password", password)}
          error={errors.password}
          autoComplete="new-password"
        />
        <Button
          type="submit"
          variant="primary"
          size="lg"
          loading={loading}
          className="w-full"
        >
          Create account
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-text-secondary">
        Already have an account?{" "}
        <Link to="/login" className="font-medium text-blue-700 hover:underline">
          Log in
        </Link>
      </p>
    </AuthLayout>
  );
}
