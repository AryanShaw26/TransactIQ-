import { Link } from "react-router-dom";
import { Lock } from "lucide-react";

import { Button } from "@/components/ui/Button";

export function Forbidden({ backTo = "/app" }: { backTo?: string }) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-blue-100 text-blue-700">
        <Lock className="h-6 w-6" aria-hidden="true" />
      </div>
      <h1 className="mt-4 text-2xl font-semibold text-ink">
        You don&apos;t have access to this
      </h1>
      <p className="mt-2 max-w-md text-sm text-text-secondary">
        Your account role does not permit viewing this section.
      </p>
      <div className="mt-6">
        <Link to={backTo}>
          <Button variant="secondary">Go back</Button>
        </Link>
      </div>
    </div>
  );
}
