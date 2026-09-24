"use client";

import { useEffect, useRef } from "react";

import { browserFetch } from "@/lib/api/browser";
import { useCart } from "@/lib/cart/cart-context";

/**
 * Folds a browser cart into the account cart after signing in.
 *
 * A visitor can fill a cart before they have an account. Once they sign in, those
 * lines are pushed to the server cart and the local copy is replaced with what the
 * server accepted, so stock limits and withdrawn items are respected.
 *
 * Runs once per mount and only when there is something to merge.
 */
export function CartMerger({ signedIn }: { signedIn: boolean }) {
  const { lines, isLoading, replaceAll } = useCart();
  const merged = useRef(false);

  useEffect(() => {
    if (!signedIn || isLoading || merged.current || lines.length === 0) return;
    merged.current = true;

    void (async () => {
      try {
        const quote = await browserFetch<{
          lines: { variant_id: number; qty: number }[];
        }>("/cart/merge", {
          method: "POST",
          body: {
            lines: lines.map((line) => ({ variant_id: line.variantId, qty: line.qty })),
            strategy: "max",
          },
        });

        replaceAll(
          quote.lines.map((line) => ({ variantId: line.variant_id, qty: line.qty })),
        );
      } catch {
        // A failed merge must not break the page; the local cart stays as it is
        // and the customer can try again from the cart page.
        merged.current = false;
      }
    })();
  }, [signedIn, isLoading, lines, replaceAll]);

  return null;
}
