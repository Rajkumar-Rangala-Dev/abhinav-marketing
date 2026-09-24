"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { QuotePublic } from "@/lib/api/types";

import { useCart } from "./cart-context";

/**
 * The priced cart, from whichever side owns it.
 *
 * Signed in, the server cart is authoritative and mutations go to the API.
 * Signed out, the browser cart is authoritative and the server only prices it.
 * Components get one shape either way and do not need to care which.
 */
export interface CartQuoteState {
  quote: QuotePublic | null;
  isLoading: boolean;
  error: string | null;
  setQty: (variantId: number, qty: number) => Promise<void>;
  remove: (variantId: number) => Promise<void>;
  clear: () => Promise<void>;
  refresh: () => Promise<void>;
  isMutating: boolean;
}

export function useCartQuote(signedIn: boolean): CartQuoteState {
  const localCart = useCart();
  const [quote, setQuote] = useState<QuotePublic | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isMutating, setIsMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Only the newest request may write to state, so a slow earlier response
  // cannot overwrite a newer one.
  const requestId = useRef(0);

  const load = useCallback(async () => {
    const id = ++requestId.current;
    setError(null);

    try {
      const result = signedIn
        ? await browserFetch<QuotePublic>("/cart")
        : await browserFetch<QuotePublic>("/cart/preview", {
            method: "POST",
            body: {
              lines: localCart.lines.map((line) => ({
                variant_id: line.variantId,
                qty: line.qty,
              })),
            },
          });

      if (id === requestId.current) setQuote(result);
    } catch (cause) {
      if (id === requestId.current) {
        setError(cause instanceof ApiError ? cause.message : "We could not load your cart.");
      }
    } finally {
      if (id === requestId.current) setIsLoading(false);
    }
  }, [signedIn, localCart.lines]);

  useEffect(() => {
    if (localCart.isLoading) return;
    void load();
  }, [load, localCart.isLoading]);

  const mutate = useCallback(
    async (action: () => Promise<void>) => {
      setIsMutating(true);
      setError(null);
      try {
        await action();
        await load();
      } catch (cause) {
        setError(
          cause instanceof ApiError ? cause.message : "That change could not be saved.",
        );
      } finally {
        setIsMutating(false);
      }
    },
    [load],
  );

  const setQty = useCallback(
    (variantId: number, qty: number) =>
      mutate(async () => {
        if (signedIn) {
          await browserFetch(`/cart/items/${variantId}`, { method: "PATCH", body: { qty } });
        }
        // Keep the local copy in step either way: it drives the header badge and
        // is what gets merged if a guest signs in later.
        localCart.setQty(variantId, qty);
      }),
    [mutate, signedIn, localCart],
  );

  const remove = useCallback(
    (variantId: number) =>
      mutate(async () => {
        if (signedIn) {
          await browserFetch(`/cart/items/${variantId}`, { method: "DELETE" });
        }
        localCart.removeItem(variantId);
      }),
    [mutate, signedIn, localCart],
  );

  const clear = useCallback(
    () =>
      mutate(async () => {
        if (signedIn) {
          await browserFetch("/cart", { method: "DELETE" });
        }
        localCart.clear();
      }),
    [mutate, signedIn, localCart],
  );

  return {
    quote,
    isLoading: isLoading || localCart.isLoading,
    error,
    setQty,
    remove,
    clear,
    refresh: load,
    isMutating,
  };
}
