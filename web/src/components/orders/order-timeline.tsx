import { Check, Clock, X } from "lucide-react";

import type { OrderDetail } from "@/lib/api/types";
import { CUSTOMER_TIMELINE, ORDER_STATUS_LABELS } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const CANCELLED_STATUSES = new Set(["cancelled", "rejected"]);

/**
 * Delivery progress.
 *
 * Two shapes: the normal five-step tracker, and a plain history when the order was
 * cancelled or rejected, where a progress bar would be misleading.
 */
export function OrderTimeline({ order }: { order: OrderDetail }) {
  const events = order.timeline ?? [];
  const reachedAt = new Map<string, string>();
  for (const event of events) {
    if (!reachedAt.has(event.status)) reachedAt.set(event.status, event.created_at);
  }

  if (CANCELLED_STATUSES.has(order.status)) {
    return (
      <ol className="space-y-4">
        {events.map((event, index) => {
          const stopped = CANCELLED_STATUSES.has(event.status);
          return (
            <li key={`${event.status}-${index}`} className="flex gap-3">
              <span
                className={cn(
                  "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full",
                  stopped ? "bg-red-100 text-red-600" : "bg-gray-100 text-gray-500",
                )}
                aria-hidden="true"
              >
                {stopped ? <X className="h-3.5 w-3.5" /> : <Check className="h-3.5 w-3.5" />}
              </span>
              <div className="min-w-0">
                <p
                  className={cn(
                    "text-sm font-medium",
                    stopped ? "text-red-700" : "text-gray-900",
                  )}
                >
                  {event.label}
                </p>
                <p className="text-xs text-gray-500">{formatMoment(event.created_at)}</p>
                {event.note && <p className="mt-0.5 text-xs text-gray-600">{event.note}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    );
  }

  const currentIndex = CUSTOMER_TIMELINE.indexOf(order.status);
  const awaitingPayment = order.status === "pending_payment" || order.status === "payment_failed";

  return (
    <ol className="relative space-y-6">
      {awaitingPayment && (
        <li className="flex gap-3">
          <span
            className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-100 text-accent-700"
            aria-hidden="true"
          >
            <Clock className="h-3.5 w-3.5" />
          </span>
          <div>
            <p className="text-sm font-medium text-accent-800">
              {ORDER_STATUS_LABELS[order.status]}
            </p>
            <p className="text-xs text-gray-500">
              Your items are held for you. Complete the payment to confirm the order.
            </p>
          </div>
        </li>
      )}

      {CUSTOMER_TIMELINE.map((status, index) => {
        const done = currentIndex >= index && currentIndex !== -1;
        const isCurrent = currentIndex === index;
        const moment = reachedAt.get(status);
        const note = events.find((event) => event.status === status)?.note;

        return (
          <li key={status} className="flex gap-3">
            <span className="relative flex flex-col items-center">
              <span
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2",
                  done
                    ? "border-brand-600 bg-brand-600 text-white"
                    : "border-gray-300 bg-white text-gray-300",
                )}
                aria-hidden="true"
              >
                {done ? (
                  <Check className="h-3.5 w-3.5" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-current" />
                )}
              </span>
              {index < CUSTOMER_TIMELINE.length - 1 && (
                <span
                  className={cn(
                    "absolute top-6 h-full w-0.5",
                    currentIndex > index ? "bg-brand-600" : "bg-gray-200",
                  )}
                  aria-hidden="true"
                />
              )}
            </span>

            <div className="min-w-0 pb-1">
              <p
                className={cn(
                  "text-sm",
                  isCurrent
                    ? "font-semibold text-brand-700"
                    : done
                      ? "font-medium text-gray-900"
                      : "text-gray-400",
                )}
              >
                {ORDER_STATUS_LABELS[status]}
                {isCurrent && (
                  <span className="ml-2 rounded-full bg-brand-100 px-2 py-0.5 text-xs font-medium text-brand-800">
                    Now
                  </span>
                )}
              </p>
              {moment && <p className="text-xs text-gray-500">{formatMoment(moment)}</p>}
              {note && done && <p className="mt-0.5 text-xs text-gray-600">{note}</p>}
            </div>
          </li>
        );
      })}

      {order.status === "failed_delivery" && (
        <li className="flex gap-3">
          <span
            className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-100 text-accent-700"
            aria-hidden="true"
          >
            <Clock className="h-3.5 w-3.5" />
          </span>
          <div>
            <p className="text-sm font-medium text-accent-800">Delivery attempt failed</p>
            <p className="text-xs text-gray-600">
              We will try again and call you to arrange a time.
            </p>
          </div>
        </li>
      )}
    </ol>
  );
}

function formatMoment(value: string): string {
  return new Date(value).toLocaleString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}
