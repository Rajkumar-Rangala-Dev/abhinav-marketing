import Link from "next/link";

import { STORE } from "@/lib/env";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-gradient-to-br from-brand-50 via-white to-accent-50">
      <header className="container-page py-6">
        <Link href="/" className="inline-flex items-center gap-2">
          <span
            className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-lg font-bold text-white"
            aria-hidden="true"
          >
            A
          </span>
          <span className="text-lg font-semibold tracking-tight text-gray-900">
            Abhinav <span className="text-brand-700">Marketing</span>
          </span>
        </Link>
      </header>

      <main className="container-page flex flex-1 items-start justify-center pb-16">
        <div className="w-full max-w-md">{children}</div>
      </main>

      <footer className="container-page py-6 text-center text-xs text-gray-500">
        Delivering fresh across {STORE.city}, within {STORE.radiusKm} km of our store.
      </footer>
    </div>
  );
}
