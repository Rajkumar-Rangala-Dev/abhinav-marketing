"use client";

import { Check, Minus, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { VariantAdmin } from "@/lib/api/types";
import { cn, formatPaise } from "@/lib/utils";

/**
 * Inline stock and price editing for one pack size.
 *
 * Stock is the field that changes most, often several times a day, so it is
 * adjustable straight from the list rather than through a form. Price sits behind
 * a small edit toggle, because changing it by accident is worse.
 */
export function StockEditor({
  variant,
  productName,
}: {
  variant: VariantAdmin;
  productName: string;
}) {
  const router = useRouter();
  const [stock, setStock] = useState(variant.stock_qty);
  const [price, setPrice] = useState((variant.price_paise / 100).toString());
  const [editingPrice, setEditingPrice] = useState(false);
  const [busy, setBusy] = useState(false);

  const stockChanged = stock !== variant.stock_qty;

  async function saveStock() {
    setBusy(true);
    try {
      await browserFetch("/admin/stock", {
        method: "POST",
        body: { adjustments: [{ variant_id: variant.id, set_to: stock }] },
      });
      toast.success(`${productName} (${variant.label}) stock set to ${stock}`);
      router.refresh();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Stock could not be saved.");
      setStock(variant.stock_qty);
    } finally {
      setBusy(false);
    }
  }

  async function savePrice() {
    const rupees = Number(price);
    if (!Number.isFinite(rupees) || rupees <= 0) {
      toast.error("Enter a price greater than zero.");
      return;
    }

    setBusy(true);
    try {
      await browserFetch("/admin/prices", {
        method: "POST",
        body: {
          changes: [{ variant_id: variant.id, price_paise: Math.round(rupees * 100) }],
        },
      });
      toast.success(`${productName} (${variant.label}) is now ${formatPaise(Math.round(rupees * 100))}`);
      setEditingPrice(false);
      router.refresh();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Price could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-3 rounded-lg border px-3 py-2 text-sm",
        variant.is_active ? "border-gray-200 bg-gray-50" : "border-gray-200 bg-gray-100 opacity-70",
      )}
    >
      <span className="min-w-20 font-medium text-gray-900">{variant.label}</span>
      <span className="font-mono text-xs text-gray-400">{variant.sku}</span>

      {editingPrice ? (
        <span className="flex items-center gap-1">
          <span className="text-gray-500">&#8377;</span>
          <input
            type="number"
            step="0.01"
            min="0.01"
            value={price}
            onChange={(event) => setPrice(event.target.value)}
            className="h-8 w-24 rounded border border-gray-300 px-2 text-sm focus:border-brand-500 focus:outline-none"
            aria-label={`Price for ${variant.label}`}
          />
          <button
            type="button"
            onClick={() => void savePrice()}
            disabled={busy}
            className="rounded bg-brand-600 px-2 py-1 text-xs font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            Save
          </button>
          <button
            type="button"
            onClick={() => {
              setEditingPrice(false);
              setPrice((variant.price_paise / 100).toString());
            }}
            className="rounded px-2 py-1 text-xs text-gray-500 hover:bg-gray-200"
          >
            Cancel
          </button>
        </span>
      ) : (
        <button
          type="button"
          onClick={() => setEditingPrice(true)}
          className="rounded px-1.5 py-0.5 font-medium text-gray-900 hover:bg-gray-200"
          title="Change price"
        >
          {formatPaise(variant.price_paise)}
        </button>
      )}

      <span className="ml-auto flex items-center gap-2">
        <span className="text-xs text-gray-500">Stock</span>

        <span className="inline-flex items-center rounded border border-gray-300 bg-white">
          <button
            type="button"
            onClick={() => setStock((value) => Math.max(0, value - 1))}
            disabled={busy || stock === 0}
            className="flex h-8 w-8 items-center justify-center text-gray-600 hover:bg-gray-50 disabled:text-gray-300"
          >
            <Minus className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="sr-only">Decrease stock</span>
          </button>

          <input
            type="number"
            min="0"
            value={stock}
            onChange={(event) => setStock(Math.max(0, Number(event.target.value) || 0))}
            className="h-8 w-14 border-x border-gray-300 text-center text-sm tabular-nums focus:outline-none"
            aria-label={`Stock for ${variant.label}`}
          />

          <button
            type="button"
            onClick={() => setStock((value) => value + 1)}
            disabled={busy}
            className="flex h-8 w-8 items-center justify-center text-gray-600 hover:bg-gray-50"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="sr-only">Increase stock</span>
          </button>
        </span>

        {stockChanged && (
          <button
            type="button"
            onClick={() => void saveStock()}
            disabled={busy}
            className="inline-flex items-center gap-1 rounded bg-brand-600 px-2 py-1.5 text-xs font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5" aria-hidden="true" />
            Save
          </button>
        )}

        {!variant.is_active && <span className="text-xs text-gray-500">hidden</span>}
        {variant.is_active && variant.stock_qty === 0 && (
          <span className="text-xs font-medium text-red-600">sold out</span>
        )}
        {variant.is_active && variant.is_low_stock && variant.stock_qty > 0 && (
          <span className="text-xs font-medium text-accent-700">low</span>
        )}
      </span>
    </div>
  );
}
