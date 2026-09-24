import { ChevronLeft, ExternalLink, MapPin, Phone, Printer, User } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { AdminOrderActions } from "@/components/admin/admin-order-actions";
import { OrderStatusBadge } from "@/components/orders/order-status-badge";
import { OrderTimeline } from "@/components/orders/order-timeline";
import { Alert } from "@/components/ui/alert";
import { ApiError } from "@/lib/api/client";
import { serverFetch } from "@/lib/api/server";
import type { OrderDetail } from "@/lib/api/types";
import { formatPaise, formatUnit } from "@/lib/utils";

interface PageProps {
  params: Promise<{ order_number: string }>;
}

export async function generateMetadata({ params }: PageProps) {
  const { order_number: orderNumber } = await params;
  return { title: `Order ${orderNumber}` };
}

export default async function AdminOrderPage({ params }: PageProps) {
  const { order_number: orderNumber } = await params;

  let order: OrderDetail;
  try {
    order = await serverFetch<OrderDetail>(
      `/admin/orders/${encodeURIComponent(orderNumber)}`,
    );
  } catch (error) {
    if (error instanceof ApiError && error.isNotFound) notFound();
    throw error;
  }

  const mapsUrl =
    order.latitude && order.longitude
      ? `https://www.google.com/maps/search/?api=1&query=${order.latitude},${order.longitude}`
      : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
          order.address_one_line,
        )}`;

  return (
    <div className="space-y-6">
      <Link
        href="/admin/orders"
        className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        Back to orders
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-mono text-xl font-bold text-gray-900 sm:text-2xl">
            {order.order_number}
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-gray-600">
            <OrderStatusBadge status={order.status} label={order.status_label} />
            <span>
              Placed{" "}
              {new Date(order.created_at).toLocaleString("en-IN", {
                day: "numeric",
                month: "short",
                hour: "numeric",
                minute: "2-digit",
              })}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <a
            href={`/admin/orders/${order.order_number}/print`}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-gray-300 px-3 text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            <Printer className="h-4 w-4" aria-hidden="true" />
            Packing slip
          </a>
          <div className="text-right">
            <p className="text-2xl font-bold text-gray-900">
              {formatPaise(order.total_paise)}
            </p>
            <p className="text-xs text-gray-500">
              {order.payment_method === "cod" ? "Collect cash" : "Paid online"}
              {order.refunded_paise > 0 &&
                ` \u00b7 ${formatPaise(order.refunded_paise)} refunded`}
            </p>
          </div>
        </div>
      </div>

      <section className="rounded-xl border border-gray-200 bg-white p-5">
        <h2 className="text-base font-semibold text-gray-900">Next steps</h2>
        <div className="mt-4">
          <AdminOrderActions order={order} />
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="text-base font-semibold text-gray-900">
              Pick list ({order.item_count} items)
            </h2>
            <table className="mt-4 w-full text-left text-sm">
              <thead className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-500">
                <tr>
                  <th className="pb-2 font-medium">Item</th>
                  <th className="pb-2 font-medium">SKU</th>
                  <th className="pb-2 text-center font-medium">Qty</th>
                  <th className="pb-2 text-right font-medium">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {(order.items ?? []).map((item) => (
                  <tr key={item.id}>
                    <td className="py-2.5">
                      <p className="font-medium text-gray-900">{item.product_name}</p>
                      <p className="text-xs text-gray-500">
                        {item.variant_label} &middot;{" "}
                        {formatUnit(item.unit, item.unit_value)}
                      </p>
                    </td>
                    <td className="py-2.5 font-mono text-xs text-gray-500">{item.sku}</td>
                    <td className="py-2.5 text-center text-base font-semibold text-gray-900">
                      {item.qty}
                    </td>
                    <td className="py-2.5 text-right text-gray-900">
                      {formatPaise(item.line_total_paise)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-gray-200 text-sm">
                <tr>
                  <td colSpan={3} className="pt-3 text-gray-600">
                    Subtotal
                  </td>
                  <td className="pt-3 text-right text-gray-900">
                    {formatPaise(order.subtotal_paise)}
                  </td>
                </tr>
                <tr>
                  <td colSpan={3} className="text-gray-600">
                    Delivery
                    {typeof order.distance_km === "number" && (
                      <span className="ml-1 text-xs text-gray-400">
                        ({order.distance_km.toFixed(1)} km)
                      </span>
                    )}
                  </td>
                  <td className="text-right text-gray-900">
                    {order.delivery_fee_paise === 0
                      ? "Free"
                      : formatPaise(order.delivery_fee_paise)}
                  </td>
                </tr>
                <tr>
                  <td colSpan={3} className="pt-1 font-semibold text-gray-900">
                    Total
                  </td>
                  <td className="pt-1 text-right font-bold text-gray-900">
                    {formatPaise(order.total_paise)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </section>

          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="text-base font-semibold text-gray-900">History</h2>
            <div className="mt-4">
              <OrderTimeline order={order} />
            </div>
          </section>
        </div>

        <aside className="space-y-4">
          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
              <User className="h-4 w-4 text-brand-600" aria-hidden="true" />
              Customer
            </h2>
            <p className="mt-2 text-sm font-medium text-gray-900">{order.contact_name}</p>
            <a
              href={`tel:${order.contact_phone.replace(/\s/g, "")}`}
              className="mt-1 inline-flex items-center gap-1.5 text-sm text-brand-700 hover:underline"
            >
              <Phone className="h-3.5 w-3.5" aria-hidden="true" />
              {order.contact_phone}
            </a>
          </section>

          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
              <MapPin className="h-4 w-4 text-brand-600" aria-hidden="true" />
              Deliver to
            </h2>
            <address className="mt-2 text-sm not-italic text-gray-700">
              {order.address_one_line}
            </address>
            <a
              href={mapsUrl}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
            >
              Open in Maps
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>

            <div className="mt-4 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-900">
              <p className="font-medium">
                {new Date(`${order.delivery_date}T00:00:00`).toLocaleDateString("en-IN", {
                  weekday: "long",
                  day: "numeric",
                  month: "long",
                })}
              </p>
              <p className="text-xs">{order.delivery_slot_label}</p>
            </div>
          </section>

          {order.customer_note && (
            <Alert tone="info" title="Note from the customer">
              {order.customer_note}
            </Alert>
          )}

          {order.cancellation_reason && (
            <Alert tone="warning" title="Reason recorded">
              {order.cancellation_reason}
            </Alert>
          )}

          {order.payment && (
            <section className="rounded-xl border border-gray-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-gray-900">Payment</h2>
              <dl className="mt-2 space-y-1 text-sm">
                <Row label="Method" value={order.payment.method === "cod" ? "Cash" : "Online"} />
                <Row label="Status" value={order.payment.status.replace(/_/g, " ")} />
                <Row label="Amount" value={formatPaise(order.payment.amount_paise)} />
                {order.payment.razorpay_payment_id && (
                  <Row label="Razorpay id" value={order.payment.razorpay_payment_id} mono />
                )}
                {order.payment.refund_status && (
                  <Row label="Refund" value={order.payment.refund_status} />
                )}
              </dl>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

function Row({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-gray-600">{label}</dt>
      <dd className={mono ? "truncate font-mono text-xs text-gray-500" : "text-gray-900"}>
        {value}
      </dd>
    </div>
  );
}
