import { LayoutDashboard, MapPin, Phone, User as UserIcon } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { SearchInput } from "@/components/shop/search-input";
import { getCategories } from "@/lib/api/catalog";
import type { User } from "@/lib/api/types";
import { env, STORE } from "@/lib/env";

import { AccountMenu } from "./account-menu";
import { CartButton } from "./cart-button";

export async function SiteHeader({ user }: { user: User | null }) {
  // The header renders even if the API is briefly unreachable; an empty nav is
  // better than a blank page.
  const categories = await getCategories().catch(() => []);

  return (
    <header className="sticky top-0 z-40 border-b border-gray-200 bg-white/95 backdrop-blur">
      <div className="bg-brand-700 text-white">
        <div className="container-page flex h-9 items-center justify-between text-xs">
          <p className="flex items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
            Delivering within {STORE.radiusKm} km of {STORE.city}
          </p>
          <a
            href={`tel:${env.storePhone.replace(/\s/g, "")}`}
            className="flex items-center gap-1.5 hover:underline"
          >
            <Phone className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">{env.storePhone}</span>
            <span className="sm:hidden">Call us</span>
          </a>
        </div>
      </div>

      <div className="container-page flex h-16 items-center gap-4">
        <Link href="/" className="flex shrink-0 items-center gap-2">
          <span
            className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-lg font-bold text-white"
            aria-hidden="true"
          >
            A
          </span>
          <span className="hidden text-lg font-semibold tracking-tight text-gray-900 sm:block">
            Abhinav <span className="text-brand-700">Marketing</span>
          </span>
        </Link>

        <div className="min-w-0 flex-1">
          {/* useSearchParams needs a Suspense boundary in a server layout. */}
          <Suspense fallback={<div className="h-11 rounded-lg bg-gray-100" />}>
            <SearchInput />
          </Suspense>
        </div>

        <nav className="flex shrink-0 items-center gap-1" aria-label="Account and cart">
          {user?.role === "admin" && (
            <Link
              href="/admin"
              className="hidden h-11 items-center gap-2 rounded-lg px-3 text-sm font-medium
                text-brand-700 transition-colors hover:bg-brand-50 sm:inline-flex"
            >
              <LayoutDashboard className="h-5 w-5" aria-hidden="true" />
              Admin
            </Link>
          )}

          {user ? (
            <AccountMenu user={user} />
          ) : (
            <Link
              href="/login"
              className="inline-flex h-11 items-center gap-2 rounded-lg px-3 text-sm font-medium
                text-gray-700 transition-colors hover:bg-gray-100"
            >
              <UserIcon className="h-5 w-5" aria-hidden="true" />
              <span className="hidden sm:inline">Sign in</span>
            </Link>
          )}

          <CartButton />
        </nav>
      </div>

      {categories.length > 0 && (
        <div className="border-t border-gray-100">
          <div className="container-page flex h-11 items-center gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            <Link
              href="/products"
              className="whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100 hover:text-brand-700"
            >
              All products
            </Link>
            {categories.map((category) => (
              <Link
                key={category.slug}
                href={`/products?category=${category.slug}`}
                className="whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100 hover:text-brand-700"
              >
                {category.name}
              </Link>
            ))}
          </div>
        </div>
      )}
    </header>
  );
}
