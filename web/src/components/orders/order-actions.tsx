"use client";

import { CreditCard, RotateCcw, XCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { OrderDetail, RazorpayCheckoutParams } from "@/lib/api/types";
import { useCart } from "@/lib/cart/cart-context";
import { openRazorpayCheckout } from "@/lib/payments/razorpay";

const ACTIVE_STATUSES = new Set([
  "pending_payment",
  "placed",
  "accepted",
  "packed",
  "out_for_delivery",
  "failed_delivery",
]);

/**
 * Buttons on the order page, plus polling while the order is in progress.
 *
 * A customer watching for their delivery should not have to reload, so an active
 * order refreshes every half minute. Polling stops once the order is settled.
 */
export function OrderActions({ order }: { order: OrderDetail }) {
  const router = useRouter();
  const cart = useCart();

  const [working, setWorking] = useState<null | "cancel" | "pay" | "reorder">(null);
  const [error, setError] = useState<string | null>(null);

  const isActive = ACTIVE_STATUSES.has(order.status);
  const awaitingPayment = order.status === "pending_payment" || order.status === "payment_failed";

  useEffect(() => {
    if (!isActive) return;
    const timer = setInterval(() => router.refresh(), 30_000);
    return () => clearInterval(timer);
  }, [isActive, router]);

  async function cancel() {
    if (!window.confirm("Cancel this order? This cannot be undone.")) return;

    setWorking("cancel");
    setError(null);
    try {
      await browserFetch(`/orders/${order.order_number}/cancel`, {
        method: "POST",
        body: { reason: "Cancelled by the customer" },
      });
      toast.success("Order cancelled");
      router.refresh();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "We could not cancel that order.");
    } finally {
      setWorking(null);
    }
  }

  async function payNow() {
    setWorking("pay");
    setError(null);
    try {
      const params = await browserFetch<RazorpayCheckoutParams>("/payments/razorpay/order", {
        method: "POST",
        body: { order_number: order.order_number },
      });

      const outcome = await openRazorpayCheckout(params);

      if (outcome.outcome === "paid") {
        await browserFetch("/payments/razorpay/verify", {
          method: "POST",
          body: {
            razorpay_order_id: outcome.razorpay_order_id,
            razorpay_payment_id: outcome.razorpay_payment_id,
            razorpay_signature: outcome.razorpay_signature,
          },
        });
        toast.success("Payment received. Your order is confirmed.");
        router.refresh();
        return;
      }

      if (outcome.outcome === "failed") setError(outcome.description);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The payment could not be started.");
    } finally {
      setWorking(null);
    }
  }

  async function reorder() {
    setWorking("reorder");
    setError(null);

    const lines = (order.items ?? []).filter((item) => item.variant_id !== null);
    if (lines.length === 0) {
      setError("These items are no longer in our catalog.");
      setWorking(null);
      return;
    }

    try {
      const quote = await browserFetch<{ lines: { variant_id: number; qty: number }[] }>(
        "/cart/merge",
        {
          method: "POST",
          body: {
            lines: lines.map((item) => ({ variant_id: item.variant_id, qty: item.qty })),
            strategy: "max",
          },
        },
      );
      cart.replaceAll(
        quote.lines.map((line) => ({ variantId: line.variant_id, qty: line.qty })),
      );

      const missing = lines.length - quote.lines.length;
      toast.success(
        missing > 0
          ? `Added to your cart. ${missing} item(s) are no longer available.`
          : "Added to your cart.",
      );
      router.push("/cart");
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "We could not rebuild that order.");
    } finally {
      setWorking(null);
    }
  }

  return (
    <div className="space-y-3">
      {error && <Alert tone="error">{error}</Alert>}

      <div className="flex flex-wrap gap-3">
        {awaitingPayment && (
          <Button onClick={() => void payNow()} loading={working === "pay"}>
            <CreditCard className="h-4 w-4" aria-hidden="true" />
            Pay now
          </Button>
        )}

        {order.can_customer_cancel && (
          <Button
            variant="outline"
            onClick={() => void cancel()}
            loading={working === "cancel"}
          >
            <XCircle className="h-4 w-4" aria-hidden="true" />
            Cancel order
          </Button>
        )}

        {!isActive && (
          <Button variant="outline" onClick={() => void reorder()} loading={working === "reorder"}>
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Order this again
          </Button>
        )}
      </div>

      {isActive && (
        <p className="text-xs text-gray-500" role="status">
          This page updates on its own while your order is in progress.
        </p>
      )}

      {!order.can_customer_cancel && isActive && !awaitingPayment && (
        <p className="text-xs text-gray-500">
          Need to change something? Call the store and we will sort it out.
        </p>
      )}
    </div>
  );
}
