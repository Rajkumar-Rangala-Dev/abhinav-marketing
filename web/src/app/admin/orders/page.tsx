import { AlertCircle } from "lucide-react";
import Link from "next/link";

import { OrderStatusBadge } from "@/components/orders/order-status-badge";
import { Pagination } from "@/components/shop/pagination";
import { EmptyState } from "@/components/ui/empty-state";
import { serverFetch } from "@/lib/api/server";
import type {
  AdminOrderCounts,
  AdminOrderSummary,
  Page,
  PageMeta,
} from "@/lib/api/types";
import { cn, formatPaise } from "@/lib/utils";

import { OrderSearch } from "./order-search";

export const metadata = { title: "Orders" };

const TABS = [
  { key: "placed", label: "New", statuses: ["placed"] },
  { key: "accepted", label: "Accepted", statuses: ["accepted"] },
  { key: "packed", label: "Packed", statuses: ["packed"] },
  { key: "out_for_delivery", label: "Out for delivery", statuses: ["out_for_delivery"] },
  { key: "pending_payment", label: "Awaiting payment", statuses: ["pending_payment"] },
  { key: "delivered", label: "Delivered", statuses: ["delivered"] },
  {
    key: "closed",
    label: "Cancelled",
    statuses: ["cancelled", "rejected", "failed_delivery"],
  },
  { key: "all", label: "All", statuses: [] },
] as const;

type SearchParams = Record<string, string | undefined>;

export default async function AdminOrdersPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const activeTab = TABS.find((tab) => tab.key === params.status) ?? TABS[0];
  const page = Math.max(1, Number(params.page ?? 1) || 1);

  const query: Record<string, string | number | undefined> = {
    page,
    page_size: 25,
    q: params.q,
    delivery_date: params.delivery_date,
  };

  // The API takes a repeated `status` parameter, so build the query string by hand.
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  for (const status of activeTab.statuses) search.append("status", status);

  const [counts, orders] = await Promise.all([
    serverFetch<AdminOrderCounts>("/admin/orders/counts"),
    serverFetch<Page<AdminOrderSummary>>(`/admin/orders?${search.toString()}`),
  ]);

  const badges: Record<string, number> = {
    placed: counts.placed,
    accepted: counts.accepted,
    packed: counts.packed,
    out_for_delivery: counts.out_for_delivery,
    pending_payment: counts.pending_payment,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">Orders</h1>
          <p className="mt-1 text-sm text-gray-600">
            {counts.total_active} in progress &middot; {counts.delivered_today} delivered today
          </p>
        </div>
        <OrderSearch />
      </div>

      <nav aria-label="Order status" className="border-b border-gray-200">
        <ul className="flex gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {TABS.map((tab) => {
            const active = tab.key === activeTab.key;
            const count = badges[tab.key];

            return (
              <li key={tab.key}>
                <Link
                  href={buildTabHref(tab.key, params)}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "inline-flex h-10 items-center gap-2 whitespace-nowrap border-b-2 px-3 text-sm font-medium",
                    active
                      ? "border-brand-600 text-brand-700"
                      : "border-transparent text-gray-600 hover:text-gray-900",
                  )}
                >
                  {tab.label}
                  {count !== undefined && count > 0 && (
                    <span
                      className={cn(
                        "rounded-full px-1.5 text-xs font-semibold",
                        tab.key === "placed"
                          ? "bg-red-100 text-red-700"
                          : "bg-gray-100 text-gray-600",
                      )}
                    >
                      {count}
                    </span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {orders.items.length === 0 ? (
        <EmptyState
          title="Nothing here"
          description={
            params.q
              ? `No orders match "${params.q}".`
              : "No orders in this stage right now."
          }
        />
      ) : (
        <>
          {/* Table on a desktop, cards on a phone: the shop owner checks this on both. */}
          <div className="hidden overflow-hidden rounded-xl border border-gray-200 bg-white lg:block">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-gray-200 bg-gray-50 text-xs uppercase tracking-wide text-gray-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Order</th>
                  <th className="px-4 py-3 font-medium">Customer</th>
                  <th className="px-4 py-3 font-medium">Delivery</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 text-right font-medium">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {orders.items.map((order) => (
                  <tr key={order.order_number} className="hover:bg-gray-50">
                    <td className="px-4 py-3">
                      <Link
                        href={`/admin/orders/${order.order_number}`}
                        className="font-mono font-medium text-brand-700 hover:underline"
                      >
                        {order.order_number}
                      </Link>
                      <p className="mt-0.5 flex items-center gap-1 text-xs text-gray-500">
                        {order.needs_attention && (
                          <AlertCircle
                            className="h-3 w-3 text-accent-500"
                            aria-label="Needs attention"
                          />
                        )}
                        {order.item_count} item{order.item_count === 1 ? "" : "s"}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-gray-900">{order.customer_name}</p>
                      <p className="text-xs text-gray-500">{order.customer_phone}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="text-gray-900">{formatDay(order.delivery_date)}</p>
                      <p className="text-xs text-gray-500">
                        {order.delivery_slot_label}
                        {typeof order.distance_km === "number" &&
                          ` \u00b7 ${order.distance_km.toFixed(1)} km`}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <OrderStatusBadge status={order.status} label={order.status_label} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <p className="font-semibold text-gray-900">
                        {formatPaise(order.total_paise)}
                      </p>
                      <p className="text-xs text-gray-500">
                        {order.payment_method === "cod" ? "Cash" : "Paid online"}
                      </p>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="space-y-3 lg:hidden">
            {orders.items.map((order) => (
              <li key={order.order_number}>
                <Link
                  href={`/admin/orders/${order.order_number}`}
                  className="block rounded-xl border border-gray-200 bg-white p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="font-mono text-sm font-semibold text-gray-900">
                        {order.order_number}
                      </p>
                      <p className="text-sm text-gray-700">{order.customer_name}</p>
                      <p className="mt-0.5 text-xs text-gray-500">
                        {formatDay(order.delivery_date)} &middot; {order.delivery_slot_label}
                      </p>
                    </div>
                    <div className="text-right">
                      <OrderStatusBadge status={order.status} label={order.status_label} />
                      <p className="mt-1 text-sm font-semibold text-gray-900">
                        {formatPaise(order.total_paise)}
                      </p>
                    </div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>

          <Pagination
            meta={orders.meta as PageMeta}
            searchParams={params}
            basePath="/admin/orders"
          />
        </>
      )}
    </div>
  );
}

function buildTabHref(status: string, params: SearchParams): string {
  const next = new URLSearchParams();
  if (status !== "placed") next.set("status", status);
  if (params.q) next.set("q", params.q);
  if (params.delivery_date) next.set("delivery_date", params.delivery_date);
  const query = next.toString();
  return query ? `/admin/orders?${query}` : "/admin/orders";
}

function formatDay(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}
