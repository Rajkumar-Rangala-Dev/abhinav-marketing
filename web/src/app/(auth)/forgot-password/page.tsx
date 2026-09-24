import type { Metadata } from "next";
import Link from "next/link";

import { ForgotPasswordForm } from "./forgot-password-form";

export const metadata: Metadata = {
  title: "Forgot your password",
  robots: { index: false, follow: false },
};

export default function ForgotPasswordPage() {
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-card sm:p-8">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900">
        Forgot your password?
      </h1>
      <p className="mt-1 text-sm text-gray-600">
        Tell us the email on your account and we will send a link to set a new password.
      </p>

      <ForgotPasswordForm />

      <p className="mt-6 text-center text-sm text-gray-600">
        <Link href="/login" className="font-medium text-brand-700 hover:underline">
          Back to sign in
        </Link>
      </p>
    </div>
  );
}
