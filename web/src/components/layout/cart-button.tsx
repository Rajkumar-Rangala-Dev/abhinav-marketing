"use client";

import { ShoppingCart } from "lucide-react";
import Link from "next/link";

import { useCart } from "@/lib/cart/cart-context";

export function CartButton() {
  const { itemCount, isLoading } = useCart();

  return (
    <Link
      href="/cart"
      className="relative inline-flex h-11 items-center gap-2 rounded-lg px-3 text-sm font-medium
        text-gray-700 transition-colors hover:bg-gray-100"
    >
      <ShoppingCart className="h-5 w-5" aria-hidden="true" />
      <span className="hidden sm:inline">Cart</span>

      {/* Rendered only after localStorage is read, so the count never flashes 0. */}
      {!isLoading && itemCount > 0 && (
        <span
          className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center
            rounded-full bg-brand-600 px-1 text-xs font-semibold text-white"
          aria-hidden="true"
        >
          {itemCount > 99 ? "99+" : itemCount}
        </span>
      )}

      <span className="sr-only">
        {isLoading
          ? "Cart"
          : itemCount === 0
            ? "Cart, empty"
            : `Cart, ${itemCount} item${itemCount === 1 ? "" : "s"}`}
      </span>
    </Link>
  );
}
