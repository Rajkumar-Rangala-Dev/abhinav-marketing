"use client";

import { ShoppingBag, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Alert } from "@/components/ui/alert";
import { Button, buttonStyles } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { BlockerPublic, CartLinePublic } from "@/lib/api/types";
import { useCartQuote } from "@/lib/cart/use-cart-quote";
import { cn, formatPaise, formatUnit } from "@/lib/utils";

import { Price } from "./price";
import { ProductImage } from "./product-image";
import { QuantityStepper } from "./quantity-stepper";

export function CartView({ signedIn }: { signedIn: boolean }) {
  const router = useRouter();
  const { quote, isLoading, error, setQty, remove, clear, isMutating } =
    useCartQuote(signedIn);

  if (isLoading) return <CartSkeleton />;

  if (error && !quote) {
    return (
      <Alert tone="error" title="We could not load your cart">
        {error}
      </Alert>
    );
  }

  if (!quote || quote.lines.length === 0) {
    return (
      <EmptyState
        icon={<ShoppingBag className="h-10 w-10" />}
        title="Your cart is empty"
        description="Fresh mushrooms, sweet corn and this morning's dairy are waiting."
        action={{ label: "Start shopping", href: "/products" }}
      />
    );
  }

  const blockingCodes = new Set(quote.blockers.map((blocker) => blocker.code));
  const itemProblems = quote.blockers.filter((blocker) => blocker.variant_id !== null);

  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_360px]">
      <div className="space-y-4">
        {error && <Alert tone="error">{error}</Alert>}

        {itemProblems.length > 0 && (
          <Alert tone="warning" title="Some items need attention">
            <ul className="mt-1 list-disc space-y-0.5 pl-4">
              {itemProblems.map((problem) => (
                <li key={`${problem.code}-${problem.variant_id}`}>{problem.message}</li>
              ))}
            </ul>
          </Alert>
        )}

        <ul className="divide-y divide-gray-200 rounded-xl border border-gray-200 bg-white">
          {quote.lines.map((line) => (
            <CartLine
              key={line.variant_id}
              line={line}
              busy={isMutating}
              onQty={(qty) => setQty(line.variant_id, qty)}
              onRemove={() => remove(line.variant_id)}
            />
          ))}
        </ul>

        <div className="flex items-center justify-between">
          <Link href="/products" className="text-sm font-medium text-brand-700 hover:underline">
            Keep shopping
          </Link>
          <Button variant="ghost" size="sm" onClick={() => void clear()} disabled={isMutating}>
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Empty cart
          </Button>
        </div>
      </div>

      <aside className="lg:sticky lg:top-28 lg:self-start">
        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-card">
          <h2 className="text-base font-semibold text-gray-900">Order summary</h2>

          <dl className="mt-4 space-y-2 text-sm">
            <Row label={`Items (${quote.item_count})`} value={formatPaise(quote.subtotal_paise)} />
            {quote.savings_paise > 0 && (
              <Row
                label="You save"
                value={`-${formatPaise(quote.savings_paise)}`}
                tone="brand"
              />
            )}
            <Row
              label="Delivery"
              value="Calculated at checkout"
              muted
            />
          </dl>

          <div className="mt-4 flex items-baseline justify-between border-t border-gray-200 pt-4">
            <span className="text-base font-semibold text-gray-900">Subtotal</span>
            <span className="text-xl font-bold text-gray-900">
              {formatPaise(quote.subtotal_paise)}
            </span>
          </div>

          {typeof quote.amount_to_free_delivery_paise === "number" &&
            quote.amount_to_free_delivery_paise > 0 && (
              <p className="mt-3 rounded-lg bg-brand-50 px-3 py-2 text-xs text-brand-800">
                Add {formatPaise(quote.amount_to_free_delivery_paise)} more for free delivery.
              </p>
            )}

          {!quote.meets_minimum && (
            <Alert tone="warning" className="mt-3">
              Our minimum order is {formatPaise(quote.min_order_paise)}. Please add{" "}
              {formatPaise(quote.shortfall_paise)} more.
            </Alert>
          )}

          {!quote.store_open && (
            <Alert tone="warning" className="mt-3" title="The shop is closed">
              {quote.blockers.find((b) => b.code === "store_closed")?.message}
            </Alert>
          )}

          <div className="mt-5">
            {signedIn ? (
              <Button
                fullWidth
                size="lg"
                disabled={!canProceed(quote.blockers)}
                onClick={() => router.push("/checkout")}
              >
                Proceed to checkout
              </Button>
            ) : (
              <Link
                href="/login?next=%2Fcheckout"
                className={buttonStyles({
                  size: "lg",
                  fullWidth: true,
                  className: !canProceed(quote.blockers)
                    ? "pointer-events-none opacity-50"
                    : undefined,
                })}
              >
                Sign in to check out
              </Link>
            )}
          </div>

          {blockingCodes.has("item_unavailable") && (
            <p className="mt-2 text-center text-xs text-gray-500">
              Update the flagged items to continue.
            </p>
          )}

          <p className="mt-4 text-center text-xs text-gray-500">
            Delivery is charged by distance and shown before you pay.
          </p>
        </div>
      </aside>
    </div>
  );
}

/** Only item and minimum-order problems stop a customer reaching checkout. */
function canProceed(blockers: BlockerPublic[]): boolean {
  const blocking = new Set(["item_unavailable", "below_minimum_order", "store_closed", "cart_empty"]);
  return !blockers.some((blocker) => blocking.has(blocker.code));
}

function Row({
  label,
  value,
  tone,
  muted,
}: {
  label: string;
  value: string;
  tone?: "brand";
  muted?: boolean;
}) {
  return (
    <div className="flex justify-between">
      <dt className="text-gray-600">{label}</dt>
      <dd
        className={cn(
          "font-medium",
          tone === "brand" ? "text-brand-700" : muted ? "text-gray-500" : "text-gray-900",
        )}
      >
        {value}
      </dd>
    </div>
  );
}

function CartLine({
  line,
  busy,
  onQty,
  onRemove,
}: {
  line: CartLinePublic;
  busy: boolean;
  onQty: (qty: number) => void;
  onRemove: () => void;
}) {
  const soldOut = line.issue === "out_of_stock";

  return (
    <li className={cn("flex gap-4 p-4", soldOut && "bg-red-50/40")}>
      <Link
        href={`/products/${line.product_slug}`}
        className="relative h-20 w-20 shrink-0 overflow-hidden rounded-lg bg-gray-50"
      >
        <ProductImage src={line.image_url} alt={line.product_name} sizes="80px" />
      </Link>

      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <Link
              href={`/products/${line.product_slug}`}
              className="line-clamp-2 text-sm font-medium text-gray-900 hover:text-brand-700"
            >
              {line.product_name}
            </Link>
            <p className="mt-0.5 text-xs text-gray-500">
              {line.variant_label} &middot; {formatUnit(line.unit, line.unit_value)}
            </p>
          </div>

          <button
            type="button"
            onClick={onRemove}
            disabled={busy}
            className="rounded-md p-1.5 text-gray-400 hover:bg-gray-100 hover:text-red-600 disabled:opacity-50"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            <span className="sr-only">
              Remove {line.product_name} {line.variant_label}
            </span>
          </button>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          {soldOut ? (
            <span className="text-sm font-medium text-red-600">Sold out</span>
          ) : (
            <QuantityStepper
              value={line.qty}
              onChange={onQty}
              min={1}
              max={Math.max(line.available_qty, 1)}
              disabled={busy}
              size="sm"
            />
          )}

          <div className="text-right">
            <Price pricePaise={line.line_total_paise} size="sm" />
            {line.qty > 1 && (
              <p className="text-xs text-gray-500">
                {formatPaise(line.unit_price_paise)} each
              </p>
            )}
          </div>
        </div>

        {line.issue === "reduced" && (
          <p className="mt-2 text-xs font-medium text-accent-700">
            You asked for {line.requested_qty}; only {line.available_qty} left.
          </p>
        )}
      </div>
    </li>
  );
}

function CartSkeleton() {
  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_360px]">
      <div className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        {[0, 1, 2].map((index) => (
          <div key={index} className="flex gap-4">
            <Skeleton className="h-20 w-20 rounded-lg" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-3 w-1/3" />
              <Skeleton className="h-9 w-32 rounded-lg" />
            </div>
          </div>
        ))}
      </div>
      <Skeleton className="h-72 rounded-xl" />
    </div>
  );
}
