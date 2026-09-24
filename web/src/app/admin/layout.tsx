import { Store } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Toaster } from "sonner";

import { AdminNav } from "@/components/admin/admin-nav";
import { StoreToggle } from "@/components/admin/store-toggle";
import { serverFetch } from "@/lib/api/server";
import type { AdminOrderCounts, SettingsAdmin } from "@/lib/api/types";
import { getCurrentUser } from "@/lib/auth/session";

export const metadata: Metadata = {
  title: { default: "Admin", template: "%s | Abhinav Marketing admin" },
  robots: { index: false, follow: false },
};

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  // Middleware already steers non-staff away; this is the real check, and the API
  // enforces it a third time on every call.
  const user = await getCurrentUser();
  if (!user) redirect("/login?next=%2Fadmin");
  if (user.role !== "admin") redirect("/");

  const [counts, settings] = await Promise.all([
    serverFetch<AdminOrderCounts>("/admin/orders/counts").catch(() => null),
    serverFetch<SettingsAdmin>("/admin/settings").catch(() => null),
  ]);

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="sticky top-0 z-40 border-b border-gray-200 bg-white">
        <div className="container-page flex h-16 items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link href="/admin" className="flex items-center gap-2">
              <span
                className="flex h-9 w-9 items-center justify-center rounded-lg bg-gray-900 text-lg font-bold text-white"
                aria-hidden="true"
              >
                A
              </span>
              <span className="hidden text-sm font-semibold text-gray-900 sm:block">
                Abhinav Marketing
                <span className="ml-1.5 rounded bg-gray-100 px-1.5 py-0.5 text-xs font-medium text-gray-600">
                  admin
                </span>
              </span>
            </Link>
          </div>

          <div className="flex items-center gap-3">
            {settings && <StoreToggle isOpen={settings.is_store_open} />}
            <Link
              href="/"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-gray-300 px-3 text-sm font-medium text-gray-700 hover:bg-gray-50"
            >
              <Store className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">View shop</span>
            </Link>
          </div>
        </div>

        <AdminNav pendingOrders={counts?.placed ?? 0} />
      </header>

      <main className="container-page py-8">{children}</main>
      <Toaster position="bottom-center" richColors closeButton />
    </div>
  );
}
