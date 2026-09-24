import {
  AlertTriangle,
  ClipboardList,
  IndianRupee,
  PackageCheck,
  ShoppingBag,
  TrendingUp,
} from "lucide-react";
import Link from "next/link";

import { Alert } from "@/components/ui/alert";
import { serverFetch } from "@/lib/api/server";
import type { AdminOrderSummary, DashboardStats, LowStockItem, Page } from "@/lib/api/types";
import { cn, formatPaise } from "@/lib/utils";

export const metadata = { title: "Dashboard" };

export default async function AdminDashboard() {
  const [stats, newOrders, lowStock] = await Promise.all([
    serverFetch<DashboardStats>("/admin/dashboard"),
    serverFetch<Page<AdminOrderSummary>>("/admin/orders", {
      query: { status: "placed", page_size: 5 },
    }),
    serverFetch<LowStockItem[]>("/admin/products/low-stock"),
  ]);

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">Today at a glance</h1>
        <p className="mt-1 text-sm text-gray-600">
          {new Date().toLocaleDateString("en-IN", {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric",
          })}
        </p>
      </div>

      {!stats.is_store_open && (
        <Alert tone="warning" title="The shop is closed">
          Customers cannot check out. Use the switch in the header to reopen.
        </Alert>
      )}

      {stats.pending_acceptance > 0 && (
        <Alert tone="info" title={`${stats.pending_acceptance} order(s) waiting for you`}>
          <Link href="/admin/orders?status=placed" className="font-medium underline">
            Review them now
          </Link>
        </Alert>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile
          icon={ShoppingBag}
          label="Orders today"
          value={String(stats.orders_today)}
          href="/admin/orders"
        />
        <StatTile
          icon={IndianRupee}
          label="Revenue today"
          value={formatPaise(stats.revenue_today_paise)}
        />
        <StatTile
          icon={ClipboardList}
          label="Waiting to accept"
          value={String(stats.pending_acceptance)}
          tone={stats.pending_acceptance > 0 ? "warning" : undefined}
          href="/admin/orders?status=placed"
        />
        <StatTile
          icon={PackageCheck}
          label="Delivered today"
          value={String(stats.delivered_today)}
        />
        <StatTile
          icon={TrendingUp}
          label="Orders this month"
          value={String(stats.orders_this_month)}
        />
        <StatTile
          icon={IndianRupee}
          label="Revenue this month"
          value={formatPaise(stats.revenue_this_month_paise)}
          href="/admin/reports"
        />
        <StatTile
          icon={AlertTriangle}
          label="Running low"
          value={String(stats.low_stock_count)}
          tone={stats.low_stock_count > 0 ? "warning" : undefined}
          href="/admin/products?low_stock=1"
        />
        <StatTile
          icon={AlertTriangle}
          label="Sold out"
          value={String(stats.out_of_stock_count)}
          tone={stats.out_of_stock_count > 0 ? "danger" : undefined}
          href="/admin/products?low_stock=1"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-gray-200 bg-white">
          <header className="flex items-center justify-between border-b border-gray-100 px-5 py-3">
            <h2 className="text-base font-semibold text-gray-900">New orders</h2>
            <Link
              href="/admin/orders?status=placed"
              className="text-sm font-medium text-brand-700 hover:underline"
            >
              View all
            </Link>
          </header>

          {newOrders.items.length === 0 ? (
            <p className="px-5 py-8 text-center text-sm text-gray-500">
              Nothing waiting. Everything is accepted.
            </p>
          ) : (
            <ul className="divide-y divide-gray-100">
              {newOrders.items.map((order) => (
                <li key={order.order_number}>
                  <Link
                    href={`/admin/orders/${order.order_number}`}
                    className="flex items-start justify-between gap-3 px-5 py-3 hover:bg-gray-50"
                  >
                    <div className="min-w-0">
                      <p className="font-mono text-sm font-medium text-gray-900">
                        {order.order_number}
                      </p>
                      <p className="line-clamp-1 text-xs text-gray-600">
                        {order.customer_name} &middot; {order.summary_line}
                      </p>
                      <p className="mt-0.5 text-xs text-gray-500">
                        {order.address_area ?? order.address_pincode} &middot;{" "}
                        {order.delivery_slot_label}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-semibold text-gray-900">
                        {formatPaise(order.total_paise)}
                      </p>
                      <p className="text-xs text-gray-500">
                        {order.payment_method === "cod" ? "Cash" : "Paid"}
                      </p>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-gray-200 bg-white">
          <header className="flex items-center justify-between border-b border-gray-100 px-5 py-3">
            <h2 className="text-base font-semibold text-gray-900">Stock to top up</h2>
            <Link
              href="/admin/products?low_stock=1"
              className="text-sm font-medium text-brand-700 hover:underline"
            >
              Manage
            </Link>
          </header>

          {lowStock.length === 0 ? (
            <p className="px-5 py-8 text-center text-sm text-gray-500">
              Everything is comfortably stocked.
            </p>
          ) : (
            <ul className="divide-y divide-gray-100">
              {lowStock.slice(0, 8).map((item) => (
                <li
                  key={item.variant_id}
                  className="flex items-center justify-between gap-3 px-5 py-3"
                >
                  <div className="min-w-0">
                    <Link
                      href={`/admin/products/${item.product_id}`}
                      className="line-clamp-1 text-sm font-medium text-gray-900 hover:text-brand-700"
                    >
                      {item.product_name}
                    </Link>
                    <p className="text-xs text-gray-500">
                      {item.variant_label} &middot; {item.sku}
                    </p>
                  </div>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-xs font-semibold",
                      item.stock_qty === 0
                        ? "bg-red-100 text-red-700"
                        : "bg-accent-100 text-accent-700",
                    )}
                  >
                    {item.stock_qty === 0 ? "Sold out" : `${item.stock_qty} left`}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

function StatTile({
  icon: Icon,
  label,
  value,
  href,
  tone,
}: {
  icon: typeof ShoppingBag;
  label: string;
  value: string;
  href?: string;
  tone?: "warning" | "danger";
}) {
  const content = (
    <div
      className={cn(
        "rounded-xl border bg-white p-4 transition-shadow",
        tone === "danger"
          ? "border-red-200"
          : tone === "warning"
            ? "border-accent-200"
            : "border-gray-200",
        href && "hover:shadow-card",
      )}
    >
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
        <Icon
          className={cn(
            "h-4 w-4",
            tone === "danger"
              ? "text-red-500"
              : tone === "warning"
                ? "text-accent-500"
                : "text-gray-400",
          )}
          aria-hidden="true"
        />
      </div>
      <p className="mt-2 text-2xl font-bold text-gray-900">{value}</p>
    </div>
  );

  return href ? <Link href={href}>{content}</Link> : content;
}
