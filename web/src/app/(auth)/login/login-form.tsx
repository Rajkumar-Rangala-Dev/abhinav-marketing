"use client";

import Link from "next/link";
import { useActionState } from "react";

import { login, type ActionResult } from "@/app/actions/auth";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";

export function LoginForm({
  next,
  justRegistered = false,
}: {
  next?: string;
  justRegistered?: boolean;
}) {
  const [state, formAction, pending] = useActionState<ActionResult | null, FormData>(
    async (_previous, formData) => login(formData),
    null,
  );

  return (
    <form action={formAction} className="mt-6 space-y-4" noValidate>
      {justRegistered && (
        <Alert tone="success">Your account is ready. Sign in to continue.</Alert>
      )}

      {state?.message && !state.ok && <Alert tone="error">{state.message}</Alert>}

      <input type="hidden" name="next" value={next ?? "/"} />

      <Input
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        inputMode="email"
        placeholder="you@example.com"
        required
        error={state?.fieldErrors?.email}
      />

      <div>
        <Input
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          error={state?.fieldErrors?.password}
        />
        <div className="mt-1.5 text-right">
          <Link
            href="/forgot-password"
            className="text-xs font-medium text-brand-700 hover:underline"
          >
            Forgot your password?
          </Link>
        </div>
      </div>

      <Button type="submit" loading={pending} fullWidth size="lg">
        Sign in
      </Button>
    </form>
  );
}
