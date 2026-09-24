import { Package } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { OrderStatusBadge } from "@/components/orders/order-status-badge";
import { Pagination } from "@/components/shop/pagination";
import { EmptyState } from "@/components/ui/empty-state";
import { serverFetch } from "@/lib/api/server";
import type { OrderSummary, Page, PageMeta } from "@/lib/api/types";
import { getSession } from "@/lib/auth/session";
import { formatPaise } from "@/lib/utils";

export const metadata: Metadata = {
  title: "My orders",
  robots: { index: false, follow: false },
};

export default async function OrdersPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  if (!(await getSession())) redirect("/login?next=%2Forders");

  const params = await searchParams;
  const page = Math.max(1, Number(params.page ?? 1) || 1);

  const response = await serverFetch<Page<OrderSummary>>("/orders", {
    query: { page, page_size: 10 },
  });

  if (response.items.length === 0) {
    return (
      <div className="container-page py-8">
        <h1 className="mb-6 text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">
          My orders
        </h1>
        <EmptyState
          icon={<Package className="h-10 w-10" />}
          title="No orders yet"
          description="Once you place an order it will appear here, with live delivery tracking."
          action={{ label: "Start shopping", href: "/products" }}
        />
      </div>
    );
  }

  return (
    <div className="container-page py-8">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">My orders</h1>
      <p className="mt-1 text-sm text-gray-600">
        {response.meta.total_items} order{response.meta.total_items === 1 ? "" : "s"} so far.
      </p>

      <ul className="mt-6 space-y-3">
        {response.items.map((order) => (
          <li key={order.order_number}>
            <Link
              href={`/orders/${order.order_number}`}
              className="block rounded-xl border border-gray-200 bg-white p-4 shadow-card
                transition-shadow hover:shadow-card-hover"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-gray-900">
                      {order.order_number}
                    </span>
                    <OrderStatusBadge status={order.status} label={order.status_label} />
                  </div>

                  <p className="mt-1 line-clamp-1 text-sm text-gray-700">
                    {order.summary_line}
                  </p>

                  <p className="mt-1 text-xs text-gray-500">
                    Placed {formatDate(order.created_at)} &middot; delivery{" "}
                    {formatDeliveryDate(order.delivery_date)}, {order.delivery_slot_label}
                  </p>
                </div>

                <div className="text-right">
                  <p className="text-base font-semibold text-gray-900">
                    {formatPaise(order.total_paise)}
                  </p>
                  <p className="text-xs text-gray-500">
                    {order.item_count} item{order.item_count === 1 ? "" : "s"} &middot;{" "}
                    {order.payment_method === "cod" ? "Cash" : "Paid online"}
                  </p>
                </div>
              </div>
            </Link>
          </li>
        ))}
      </ul>

      <div className="mt-8">
        <Pagination
          meta={response.meta as PageMeta}
          searchParams={{ page: params.page }}
          basePath="/orders"
        />
      </div>
    </div>
  );
}

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function formatDeliveryDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}
