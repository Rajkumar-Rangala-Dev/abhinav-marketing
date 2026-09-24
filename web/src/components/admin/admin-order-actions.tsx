"use client";

import { Ban, Check, IndianRupee, PackageCheck, Truck, XCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/form";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { OrderDetail } from "@/lib/api/types";
import { formatPaise } from "@/lib/utils";

/**
 * The controls that move an order along.
 *
 * Only the transitions the API will actually accept are offered, so the shop owner
 * is never presented with a button that returns an error. Anything that spends
 * money or disappoints a customer asks for a reason first.
 */
export function AdminOrderActions({ order }: { order: OrderDetail }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");

  async function call(
    label: string,
    path: string,
    body: Record<string, unknown>,
    successMessage: string,
  ) {
    setBusy(label);
    setError(null);
    try {
      await browserFetch(`/admin/orders/${order.order_number}/${path}`, {
        method: "POST",
        body,
      });
      toast.success(successMessage);
      setRejecting(false);
      setReason("");
      router.refresh();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "That could not be saved.");
    } finally {
      setBusy(null);
    }
  }

  const next = nextStep(order.status);

  return (
    <div className="space-y-4">
      {error && <Alert tone="error">{error}</Alert>}

      {order.status === "pending_payment" && (
        <Alert tone="warning">
          This order has not been paid for yet. It can be accepted once the payment clears, or
          it will be released automatically if the customer never pays.
        </Alert>
      )}

      <div className="flex flex-wrap gap-3">
        {order.status === "placed" && (
          <Button
            loading={busy === "accept"}
            onClick={() =>
              void call("accept", "accept", {}, "Order accepted. The customer has been emailed.")
            }
          >
            <Check className="h-4 w-4" aria-hidden="true" />
            Accept order
          </Button>
        )}

        {next && (
          <Button
            variant={order.status === "placed" ? "outline" : "primary"}
            loading={busy === next.status}
            onClick={() =>
              void call(
                next.status,
                "status",
                { status: next.status },
                next.successMessage,
              )
            }
          >
            <next.icon className="h-4 w-4" aria-hidden="true" />
            {next.label}
          </Button>
        )}

        {order.status === "out_for_delivery" && (
          <Button
            variant="outline"
            loading={busy === "failed_delivery"}
            onClick={() =>
              void call(
                "failed_delivery",
                "status",
                { status: "failed_delivery", note: "Nobody available at the address." },
                "Marked as a failed delivery attempt.",
              )
            }
          >
            <Ban className="h-4 w-4" aria-hidden="true" />
            Delivery failed
          </Button>
        )}

        {canReject(order.status) && !rejecting && (
          <Button variant="danger" onClick={() => setRejecting(true)}>
            <XCircle className="h-4 w-4" aria-hidden="true" />
            {order.status === "placed" ? "Decline order" : "Cancel order"}
          </Button>
        )}

        {canRefund(order) && (
          <Button
            variant="outline"
            loading={busy === "refund"}
            onClick={() => {
              if (
                !window.confirm(
                  `Refund ${formatPaise(order.total_paise - order.refunded_paise)} to the customer?`,
                )
              ) {
                return;
              }
              void call(
                "refund",
                "refund",
                { reason: "Refunded by the store" },
                "Refund started with Razorpay.",
              );
            }}
          >
            <IndianRupee className="h-4 w-4" aria-hidden="true" />
            Refund
          </Button>
        )}
      </div>

      {rejecting && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <Textarea
            label={
              order.status === "placed"
                ? "Why are you declining this order?"
                : "Why are you cancelling this order?"
            }
            name="reason"
            value={reason}
            onChange={(event) => setReason(event.target.value.slice(0, 500))}
            placeholder="The mushrooms did not arrive from the farm today."
            hint="This is shown to the customer and included in their email."
            rows={2}
          />

          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              variant="danger"
              size="sm"
              disabled={reason.trim().length < 3}
              loading={busy === "reject" || busy === "cancelled"}
              onClick={() => {
                if (order.status === "placed") {
                  void call(
                    "reject",
                    "reject",
                    { reason: reason.trim() },
                    order.payment_status === "paid"
                      ? "Order declined and the refund has been started."
                      : "Order declined and the customer has been emailed.",
                  );
                } else {
                  void call(
                    "cancelled",
                    "status",
                    { status: "cancelled", note: reason.trim() },
                    "Order cancelled.",
                  );
                }
              }}
            >
              Confirm
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setRejecting(false);
                setReason("");
              }}
            >
              Keep the order
            </Button>
          </div>

          {order.payment_status === "paid" && (
            <p className="mt-2 text-xs text-red-700">
              {formatPaise(order.total_paise - order.refunded_paise)} will be refunded
              automatically.
            </p>
          )}
        </div>
      )}

      {isFinished(order.status) && (
        <p className="text-sm text-gray-500">
          This order is closed. Nothing further to do.
        </p>
      )}
    </div>
  );
}

function nextStep(status: string) {
  switch (status) {
    case "accepted":
      return {
        status: "packed",
        label: "Mark as packed",
        icon: PackageCheck,
        successMessage: "Marked as packed.",
      };
    case "packed":
      return {
        status: "out_for_delivery",
        label: "Send out for delivery",
        icon: Truck,
        successMessage: "Out for delivery. The customer has been emailed.",
      };
    case "out_for_delivery":
      return {
        status: "delivered",
        label: "Mark as delivered",
        icon: Check,
        successMessage: "Delivered. Nice work.",
      };
    case "failed_delivery":
      return {
        status: "out_for_delivery",
        label: "Send out again",
        icon: Truck,
        successMessage: "Out for delivery again.",
      };
    default:
      return null;
  }
}

function canReject(status: string): boolean {
  return ["placed", "accepted", "packed", "failed_delivery"].includes(status);
}

function canRefund(order: OrderDetail): boolean {
  return (
    order.payment_method === "razorpay" &&
    order.payment_status === "paid" &&
    order.refunded_paise < order.total_paise
  );
}

function isFinished(status: string): boolean {
  return ["delivered", "cancelled", "rejected"].includes(status);
}
