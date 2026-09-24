import type { Metadata } from "next";
import Link from "next/link";

import { Alert } from "@/components/ui/alert";

import { ResetPasswordForm } from "./reset-password-form";

export const metadata: Metadata = {
  title: "Set a new password",
  robots: { index: false, follow: false },
};

export default async function ResetPasswordPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const { token } = await searchParams;

  if (!token) {
    return (
      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-card sm:p-8">
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">
          This link is incomplete
        </h1>
        <Alert tone="error" className="mt-4">
          The reset link is missing its token. Please request a new one.
        </Alert>
        <p className="mt-6 text-center text-sm">
          <Link
            href="/forgot-password"
            className="font-medium text-brand-700 hover:underline"
          >
            Request a new link
          </Link>
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-card sm:p-8">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900">Set a new password</h1>
      <p className="mt-1 text-sm text-gray-600">
        Choose something you have not used here before. This link works once.
      </p>

      <ResetPasswordForm token={token} />
    </div>
  );
}
