"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

/**
 * Client-side cart.
 *
 * A visitor can fill a cart before signing in, so quantities are kept in
 * localStorage keyed by variant id. Once accounts and the server cart are in
 * play, this store is what gets merged into it at sign-in, and it stays the
 * source of truth for the header badge so the count updates without a round
 * trip.
 */

const STORAGE_KEY = "abhinav.cart.v1";

export interface CartLine {
  variantId: number;
  qty: number;
}

interface CartContextValue {
  lines: CartLine[];
  itemCount: number;
  /** True until localStorage has been read, so the badge does not flash. */
  isLoading: boolean;
  qtyOf: (variantId: number) => number;
  addItem: (variantId: number, qty?: number, max?: number) => void;
  setQty: (variantId: number, qty: number) => void;
  removeItem: (variantId: number) => void;
  clear: () => void;
  replaceAll: (lines: CartLine[]) => void;
}

const CartContext = createContext<CartContextValue | null>(null);

function readStoredLines(): CartLine[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (line): line is CartLine =>
          typeof line === "object" &&
          line !== null &&
          Number.isInteger((line as CartLine).variantId) &&
          Number.isInteger((line as CartLine).qty) &&
          (line as CartLine).qty > 0,
      )
      .map((line) => ({ variantId: line.variantId, qty: line.qty }));
  } catch {
    // Corrupt or unavailable storage should never break the shop.
    return [];
  }
}

export function CartProvider({ children }: { children: React.ReactNode }) {
  const [lines, setLines] = useState<CartLine[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Read once on mount: localStorage is unavailable during server rendering.
  useEffect(() => {
    setLines(readStoredLines());
    setIsLoading(false);
  }, []);

  useEffect(() => {
    if (isLoading) return;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(lines));
    } catch {
      // Private browsing or a full quota: the cart still works for this session.
    }
  }, [lines, isLoading]);

  // Keep two open tabs in agreement.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === STORAGE_KEY) setLines(readStoredLines());
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const qtyOf = useCallback(
    (variantId: number) => lines.find((line) => line.variantId === variantId)?.qty ?? 0,
    [lines],
  );

  const addItem = useCallback((variantId: number, qty = 1, max = Number.MAX_SAFE_INTEGER) => {
    setLines((current) => {
      const existing = current.find((line) => line.variantId === variantId);
      if (!existing) return [...current, { variantId, qty: Math.min(qty, max) }];
      return current.map((line) =>
        line.variantId === variantId ? { ...line, qty: Math.min(line.qty + qty, max) } : line,
      );
    });
  }, []);

  const setQty = useCallback((variantId: number, qty: number) => {
    setLines((current) =>
      qty <= 0
        ? current.filter((line) => line.variantId !== variantId)
        : current.map((line) => (line.variantId === variantId ? { ...line, qty } : line)),
    );
  }, []);

  const removeItem = useCallback((variantId: number) => {
    setLines((current) => current.filter((line) => line.variantId !== variantId));
  }, []);

  const clear = useCallback(() => setLines([]), []);

  const replaceAll = useCallback((next: CartLine[]) => setLines(next), []);

  const value = useMemo<CartContextValue>(
    () => ({
      lines,
      itemCount: lines.reduce((total, line) => total + line.qty, 0),
      isLoading,
      qtyOf,
      addItem,
      setQty,
      removeItem,
      clear,
      replaceAll,
    }),
    [lines, isLoading, qtyOf, addItem, setQty, removeItem, clear, replaceAll],
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartContextValue {
  const context = useContext(CartContext);
  if (!context) {
    throw new Error("useCart must be used inside a CartProvider");
  }
  return context;
}
