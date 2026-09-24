"use client";

import { useActionState } from "react";

import { requestPasswordReset, type ActionResult } from "@/app/actions/auth";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";

export function ForgotPasswordForm() {
  const [state, formAction, pending] = useActionState<ActionResult | null, FormData>(
    async (_previous, formData) => requestPasswordReset(formData),
    null,
  );

  // Success is deliberately vague about whether the address exists.
  if (state?.ok) {
    return (
      <div className="mt-6">
        <Alert tone="success" title="Check your inbox">
          {state.message}
        </Alert>
        <p className="mt-4 text-sm text-gray-600">
          Nothing arrived after a few minutes? Check your spam folder, or call the store
          and we will help.
        </p>
      </div>
    );
  }

  return (
    <form action={formAction} className="mt-6 space-y-4" noValidate>
      {state?.message && !state.ok && <Alert tone="error">{state.message}</Alert>}

      <Input
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        inputMode="email"
        placeholder="you@example.com"
        required
      />

      <Button type="submit" loading={pending} fullWidth size="lg">
        Send the reset link
      </Button>
    </form>
  );
}
