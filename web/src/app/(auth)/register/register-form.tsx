"use client";

import { useActionState } from "react";

import { register, type ActionResult } from "@/app/actions/auth";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";

export function RegisterForm({ next }: { next?: string }) {
  const [state, formAction, pending] = useActionState<ActionResult | null, FormData>(
    async (_previous, formData) => register(formData),
    null,
  );

  return (
    <form action={formAction} className="mt-6 space-y-4" noValidate>
      {state?.message && !state.ok && <Alert tone="error">{state.message}</Alert>}

      <input type="hidden" name="next" value={next ?? "/"} />

      <Input
        label="Full name"
        name="name"
        autoComplete="name"
        placeholder="Priya Sharma"
        required
        error={state?.fieldErrors?.name}
      />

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

      <Input
        label="Mobile number"
        name="phone"
        type="tel"
        autoComplete="tel"
        inputMode="numeric"
        placeholder="98765 43210"
        hint="So our delivery person can reach you. Indian mobile numbers only."
        error={state?.fieldErrors?.phone}
      />

      <Input
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        required
        hint="At least 8 characters, with a letter and a number."
        error={state?.fieldErrors?.password}
      />

      <Button type="submit" loading={pending} fullWidth size="lg">
        Create account
      </Button>

      <p className="text-center text-xs text-gray-500">
        By creating an account you agree to our{" "}
        <a href="/terms" className="underline hover:text-gray-700">
          terms
        </a>{" "}
        and{" "}
        <a href="/privacy" className="underline hover:text-gray-700">
          privacy policy
        </a>
        .
      </p>
    </form>
  );
}
