"use client";

import Link from "next/link";
import { useActionState } from "react";

import { resetPassword, type ActionResult } from "@/app/actions/auth";
import { Alert } from "@/components/ui/alert";
import { Button, buttonStyles } from "@/components/ui/button";
import { Input } from "@/components/ui/form";

export function ResetPasswordForm({ token }: { token: string }) {
  const [state, formAction, pending] = useActionState<ActionResult | null, FormData>(
    async (_previous, formData) => resetPassword(formData),
    null,
  );

  if (state?.ok) {
    return (
      <div className="mt-6 space-y-4">
        <Alert tone="success" title="Password updated">
          {state.message}
        </Alert>
        <Link href="/login" className={buttonStyles({ fullWidth: true, size: "lg" })}>
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <form action={formAction} className="mt-6 space-y-4" noValidate>
      {state?.message && !state.ok && <Alert tone="error">{state.message}</Alert>}

      <input type="hidden" name="token" value={token} />

      <Input
        label="New password"
        name="new_password"
        type="password"
        autoComplete="new-password"
        required
        hint="At least 8 characters, with a letter and a number."
        error={state?.fieldErrors?.new_password}
      />

      <Input
        label="Confirm new password"
        name="confirm_password"
        type="password"
        autoComplete="new-password"
        required
        error={state?.fieldErrors?.confirm_password}
      />

      <Button type="submit" loading={pending} fullWidth size="lg">
        Save new password
      </Button>

      <p className="text-center text-xs text-gray-500">
        For your safety this signs you out everywhere else.
      </p>
    </form>
  );
}
