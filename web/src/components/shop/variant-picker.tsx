"use client";

import { Check, ShoppingCart } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { ProductDetail, ProductVariant } from "@/lib/api/types";
import { useCart } from "@/lib/cart/cart-context";
import { cn, formatUnit } from "@/lib/utils";

import { Price } from "./price";
import { QuantityStepper } from "./quantity-stepper";
import { StockBadge } from "./stock-badge";

/**
 * Pack-size chooser and add-to-cart control on the product page.
 *
 * Defaults to the cheapest available pack rather than the first one listed, so a
 * sold-out small pack does not greet the customer with a disabled button.
 */
export function VariantPicker({ product }: { product: ProductDetail }) {
  const { addItem, qtyOf } = useCart();

  const [selectedId, setSelectedId] = useState<number>(
    () => (product.variants.find((v) => v.is_available) ?? product.variants[0]!).id,
  );
  const [qty, setQty] = useState(1);

  const selected = product.variants.find((v) => v.id === selectedId) ?? product.variants[0]!;
  const inCart = qtyOf(selected.id);
  const maxAddable = Math.max(selected.available_qty - inCart, 0);
  const canAdd = selected.is_available && maxAddable > 0;

  function onSelect(variant: ProductVariant) {
    setSelectedId(variant.id);
    setQty(1);
  }

  function onAdd() {
    addItem(selected.id, Math.min(qty, maxAddable), selected.available_qty);
    toast.success(`${product.name} (${selected.label}) added to cart`, {
      description: qty > 1 ? `Quantity: ${qty}` : undefined,
    });
    setQty(1);
  }

  return (
    <div className="space-y-6">
      <fieldset>
        <legend className="text-sm font-medium text-gray-900">
          Choose a pack size
          <span className="ml-2 font-normal text-gray-500">
            ({product.variants.length} available)
          </span>
        </legend>

        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {product.variants.map((variant) => {
            const active = variant.id === selectedId;
            const soldOut = !variant.is_available;

            return (
              <label
                key={variant.id}
                className={cn(
                  "relative flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors",
                  active
                    ? "border-brand-600 bg-brand-50 ring-1 ring-brand-600"
                    : "border-gray-300 bg-white hover:border-gray-400",
                  soldOut && "cursor-not-allowed opacity-60",
                )}
              >
                <input
                  type="radio"
                  name="variant"
                  value={variant.id}
                  checked={active}
                  disabled={soldOut}
                  onChange={() => onSelect(variant)}
                  className="mt-1 h-4 w-4 border-gray-300 text-brand-600 focus:ring-brand-500"
                />

                <span className="flex-1">
                  <span className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-900">{variant.label}</span>
                    {active && (
                      <Check className="h-4 w-4 text-brand-600" aria-hidden="true" />
                    )}
                  </span>

                  <Price
                    pricePaise={variant.price_paise}
                    mrpPaise={variant.mrp_paise}
                    size="sm"
                    className="mt-1"
                  />

                  <span className="mt-1 block text-xs text-gray-500">
                    {formatUnit(variant.unit, variant.unit_value)}
                  </span>

                  {soldOut && (
                    <span className="mt-1 block text-xs font-medium text-red-600">
                      Currently sold out
                    </span>
                  )}
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>

      <div className="rounded-xl border border-gray-200 bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Price
            pricePaise={selected.price_paise}
            mrpPaise={selected.mrp_paise}
            size="lg"
          />
          <StockBadge status={selected.stock_status} />
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <QuantityStepper
            value={qty}
            onChange={setQty}
            max={Math.max(maxAddable, 1)}
            disabled={!canAdd}
          />

          <Button
            onClick={onAdd}
            disabled={!canAdd}
            size="lg"
            className="flex-1 sm:flex-none"
          >
            <ShoppingCart className="h-5 w-5" aria-hidden="true" />
            {selected.is_available ? "Add to cart" : "Sold out"}
          </Button>
        </div>

        {inCart > 0 && (
          <p className="mt-3 text-sm text-brand-700">
            {inCart} already in your cart
          </p>
        )}

        {selected.is_available && maxAddable === 0 && inCart > 0 && (
          <p className="mt-1 text-sm text-gray-500">
            That is all we have of this pack right now.
          </p>
        )}

        {selected.is_available && selected.available_qty < selected.max_order_qty && (
          <p className="mt-1 text-xs text-gray-500">
            Only {selected.available_qty} left in stock.
          </p>
        )}
      </div>
    </div>
  );
}
