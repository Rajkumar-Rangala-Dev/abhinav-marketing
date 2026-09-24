import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { getSession } from "@/lib/auth/session";

import { LoginForm } from "./login-form";

export const metadata: Metadata = {
  title: "Sign in",
  description: "Sign in to order fresh mushrooms, corn and dairy in Visakhapatnam.",
  robots: { index: false, follow: true },
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string; registered?: string }>;
}) {
  const params = await searchParams;

  // Already signed in: no reason to show the form again.
  if (await getSession()) redirect(params.next ?? "/");

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-card sm:p-8">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900">Welcome back</h1>
      <p className="mt-1 text-sm text-gray-600">
        Sign in to check out, track an order or reorder your usuals.
      </p>

      <LoginForm next={params.next} justRegistered={params.registered === "1"} />

      <p className="mt-6 text-center text-sm text-gray-600">
        New here?{" "}
        <Link
          href={
            params.next
              ? `/register?next=${encodeURIComponent(params.next)}`
              : "/register"
          }
          className="font-medium text-brand-700 hover:underline"
        >
          Create an account
        </Link>
      </p>
    </div>
  );
}
