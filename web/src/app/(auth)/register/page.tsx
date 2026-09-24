import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { getSession } from "@/lib/auth/session";

import { RegisterForm } from "./register-form";

export const metadata: Metadata = {
  title: "Create an account",
  description:
    "Create your Abhinav Marketing account to order fresh produce and dairy in Visakhapatnam.",
  robots: { index: false, follow: true },
};

export default async function RegisterPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const params = await searchParams;
  if (await getSession()) redirect(params.next ?? "/");

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-card sm:p-8">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900">Create your account</h1>
      <p className="mt-1 text-sm text-gray-600">
        It takes a minute, and your delivery details are saved for next time.
      </p>

      <RegisterForm next={params.next} />

      <p className="mt-6 text-center text-sm text-gray-600">
        Already have an account?{" "}
        <Link
          href={params.next ? `/login?next=${encodeURIComponent(params.next)}` : "/login"}
          className="font-medium text-brand-700 hover:underline"
        >
          Sign in
        </Link>
      </p>
    </div>
  );
}
