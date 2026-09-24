import { ChevronLeft, MapPin, Phone, Receipt } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { OrderActions } from "@/components/orders/order-actions";
import { OrderStatusBadge } from "@/components/orders/order-status-badge";
import { OrderTimeline } from "@/components/orders/order-timeline";
import { ProductImage } from "@/components/shop/product-image";
import { Alert } from "@/components/ui/alert";
import { ApiError } from "@/lib/api/client";
import { serverFetch } from "@/lib/api/server";
import type { OrderDetail } from "@/lib/api/types";
import { getSession } from "@/lib/auth/session";
import { env } from "@/lib/env";
import { formatPaise, formatUnit } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Order details",
  robots: { index: false, follow: false },
};

interface PageProps {
  params: Promise<{ order_number: string }>;
  searchParams: Promise<{ placed?: string; paid?: string; payment?: string }>;
}

export default async function OrderPage({ params, searchParams }: PageProps) {
  const { order_number: orderNumber } = await params;
  const flags = await searchParams;

  if (!(await getSession())) {
    redirect(`/login?next=${encodeURIComponent(`/orders/${orderNumber}`)}`);
  }

  let order: OrderDetail;
  try {
    order = await serverFetch<OrderDetail>(`/orders/${encodeURIComponent(orderNumber)}`);
  } catch (error) {
    if (error instanceof ApiError && error.isNotFound) notFound();
    throw error;
  }

  return (
    <div className="container-page py-8">
      <Link
        href="/orders"
        className="mb-4 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        All orders
      </Link>

      {flags.placed === "1" && (
        <Alert tone="success" title="Order placed" className="mb-6">
          Thank you. We have your order and will confirm it shortly. A confirmation email is
          on its way.
        </Alert>
      )}
      {flags.paid === "1" && (
        <Alert tone="success" title="Payment received" className="mb-6">
          Your order is confirmed. We will start getting it ready.
        </Alert>
      )}
      {flags.payment === "incomplete" && (
        <Alert tone="warning" title="Payment not completed" className="mb-6">
          Your order is saved and your items are held. Use <strong>Pay now</strong> below to
          finish, or cancel if you have changed your mind.
        </Alert>
      )}

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-mono text-xl font-bold tracking-tight text-gray-900 sm:text-2xl">
            {order.order_number}
          </h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-gray-600">
            <OrderStatusBadge status={order.status} label={order.status_label} />
            <span>
              Placed{" "}
              {new Date(order.created_at).toLocaleString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric",
                hour: "numeric",
                minute: "2-digit",
              })}
            </span>
          </p>
        </div>

        <div className="text-right">
          <p className="text-2xl font-bold text-gray-900">{formatPaise(order.total_paise)}</p>
          <p className="text-xs text-gray-500">
            {order.payment_method === "cod" ? "Cash on delivery" : "Paid online"}
            {order.payment_status === "refunded" && " \u00b7 refunded"}
          </p>
        </div>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="text-base font-semibold text-gray-900">Delivery progress</h2>
            <div className="mt-5">
              <OrderTimeline order={order} />
            </div>
          </section>

          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="text-base font-semibold text-gray-900">
              Items ({order.item_count})
            </h2>
            <ul className="mt-4 divide-y divide-gray-100">
              {(order.items ?? []).map((item) => (
                <li key={item.id} className="flex gap-3 py-3">
                  <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-gray-50">
                    <ProductImage src={item.image_url} alt={item.product_name} sizes="56px" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-gray-900">{item.product_name}</p>
                    <p className="text-xs text-gray-500">
                      {item.variant_label} &middot; {formatUnit(item.unit, item.unit_value)}{" "}
                      &times; {item.qty}
                    </p>
                  </div>
                  <p className="text-sm font-medium text-gray-900">
                    {formatPaise(item.line_total_paise)}
                  </p>
                </li>
              ))}
            </ul>

            <dl className="mt-4 space-y-1.5 border-t border-gray-200 pt-4 text-sm">
              <MoneyRow label="Subtotal" value={formatPaise(order.subtotal_paise)} />
              <MoneyRow
                label="Delivery"
                value={
                  order.delivery_fee_paise === 0
                    ? "Free"
                    : formatPaise(order.delivery_fee_paise)
                }
              />
              {order.discount_paise > 0 && (
                <MoneyRow label="Discount" value={`-${formatPaise(order.discount_paise)}`} />
              )}
              <div className="flex justify-between border-t border-gray-200 pt-2">
                <dt className="font-semibold text-gray-900">Total</dt>
                <dd className="font-bold text-gray-900">{formatPaise(order.total_paise)}</dd>
              </div>
              {order.refunded_paise > 0 && (
                <MoneyRow
                  label="Refunded"
                  value={`-${formatPaise(order.refunded_paise)}`}
                  tone="brand"
                />
              )}
            </dl>
          </section>

          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="text-base font-semibold text-gray-900">What next</h2>
            <div className="mt-4">
              <OrderActions order={order} />
            </div>
          </section>
        </div>

        <aside className="space-y-4">
          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
              <MapPin className="h-4 w-4 text-brand-600" aria-hidden="true" />
              Delivering to
            </h2>
            <address className="mt-2 space-y-0.5 text-sm not-italic text-gray-700">
              <p className="font-medium text-gray-900">{order.contact_name}</p>
              <p>{order.address_one_line}</p>
              <p className="text-gray-500">{order.contact_phone}</p>
            </address>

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

            {order.customer_note && (
              <p className="mt-3 text-xs text-gray-600">
                <span className="font-medium">Your note:</span> {order.customer_note}
              </p>
            )}
          </section>

          {order.cancellation_reason && (
            <Alert tone="warning" title="Why this order stopped">
              {order.cancellation_reason}
            </Alert>
          )}

          {order.payment && (
            <section className="rounded-xl border border-gray-200 bg-white p-5">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
                <Receipt className="h-4 w-4 text-brand-600" aria-hidden="true" />
                Payment
              </h2>
              <dl className="mt-2 space-y-1 text-sm">
                <div className="flex justify-between">
                  <dt className="text-gray-600">Method</dt>
                  <dd className="text-gray-900">
                    {order.payment.method === "cod"
                      ? "Cash on delivery"
                      : (order.payment.payment_method_detail ?? "Online")}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-gray-600">Status</dt>
                  <dd className="text-gray-900">{order.payment.status.replace(/_/g, " ")}</dd>
                </div>
                {order.payment.razorpay_payment_id && (
                  <div className="flex justify-between gap-2">
                    <dt className="text-gray-600">Reference</dt>
                    <dd className="truncate font-mono text-xs text-gray-500">
                      {order.payment.razorpay_payment_id}
                    </dd>
                  </div>
                )}
              </dl>
            </section>
          )}

          <section className="rounded-xl border border-gray-200 bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
              <Phone className="h-4 w-4 text-brand-600" aria-hidden="true" />
              Need help?
            </h2>
            <p className="mt-2 text-sm text-gray-600">
              Call us and quote {order.order_number}.
            </p>
            <a
              href={`tel:${env.storePhone.replace(/\s/g, "")}`}
              className="mt-1 inline-block text-sm font-medium text-brand-700 hover:underline"
            >
              {env.storePhone}
            </a>
          </section>
        </aside>
      </div>
    </div>
  );
}

function MoneyRow({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: "brand";
}) {
  return (
    <div className="flex justify-between">
      <dt className="text-gray-600">{label}</dt>
      <dd className={tone === "brand" ? "font-medium text-brand-700" : "text-gray-900"}>
        {value}
      </dd>
    </div>
  );
}
