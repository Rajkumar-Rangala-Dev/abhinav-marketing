import { Download, TrendingUp } from "lucide-react";
import Link from "next/link";

import { buttonStyles } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { serverFetch } from "@/lib/api/server";
import type { SalesReport } from "@/lib/api/types";
import { formatPaise } from "@/lib/utils";

import { DateRangeForm } from "./date-range-form";

export const metadata = { title: "Reports" };

function defaultRange(): { start: string; end: string } {
  const end = new Date();
  const start = new Date();
  start.setDate(start.getDate() - 29);
  return { start: isoDate(start), end: isoDate(end) };
}

function isoDate(value: Date): string {
  return value.toISOString().slice(0, 10);
}

export default async function AdminReportsPage({
  searchParams,
}: {
  searchParams: Promise<{ start_date?: string; end_date?: string }>;
}) {
  const params = await searchParams;
  const fallback = defaultRange();
  const start = params.start_date ?? fallback.start;
  const end = params.end_date ?? fallback.end;

  const report = await serverFetch<SalesReport>("/admin/reports/sales", {
    query: { start_date: start, end_date: end },
  });

  const csvHref = `/api/proxy/admin/reports/sales.csv?start_date=${start}&end_date=${end}`;
  const peakRevenue = Math.max(1, ...report.by_day.map((row) => row.revenue_paise));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">Sales</h1>
          <p className="mt-1 text-sm text-gray-600">
            Cancelled, declined and unpaid orders are left out of revenue.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <DateRangeForm start={start} end={end} />
          <a href={csvHref} className={buttonStyles({ variant: "outline" })}>
            <Download className="h-4 w-4" aria-hidden="true" />
            CSV
          </a>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label="Revenue" value={formatPaise(report.revenue_paise)} highlight />
        <Tile label="Orders" value={String(report.order_count)} />
        <Tile label="Average order" value={formatPaise(report.average_order_paise)} />
        <Tile label="Delivery fees" value={formatPaise(report.delivery_fee_paise)} />
        <Tile label="Delivered" value={String(report.delivered_count)} />
        <Tile label="Cancelled or declined" value={String(report.cancelled_count)} />
        <Tile label="Paid online" value={String(report.online_count)} />
        <Tile label="Cash on delivery" value={String(report.cod_count)} />
      </div>

      {report.refunded_paise > 0 && (
        <p className="rounded-lg border border-accent-200 bg-accent-50 px-4 py-3 text-sm text-accent-800">
          {formatPaise(report.refunded_paise)} was refunded in this period.
        </p>
      )}

      {report.order_count === 0 ? (
        <EmptyState
          icon={<TrendingUp className="h-10 w-10" />}
          title="No orders in this period"
          description="Try a wider date range."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-xl border border-gray-200 bg-white">
            <header className="border-b border-gray-100 px-5 py-3">
              <h2 className="text-base font-semibold text-gray-900">Day by day</h2>
            </header>
            <ul className="divide-y divide-gray-100">
              {report.by_day.map((row) => (
                <li key={row.day} className="px-5 py-2.5">
                  <div className="flex items-center justify-between gap-3 text-sm">
                    <span className="text-gray-700">
                      {new Date(`${row.day}T00:00:00`).toLocaleDateString("en-IN", {
                        weekday: "short",
                        day: "numeric",
                        month: "short",
                      })}
                    </span>
                    <span className="text-gray-500">
                      {row.order_count} order{row.order_count === 1 ? "" : "s"}
                    </span>
                    <span className="w-24 text-right font-medium text-gray-900">
                      {formatPaise(row.revenue_paise)}
                    </span>
                  </div>
                  {/* A plain bar keeps this readable without a charting library. */}
                  <div
                    className="mt-1 h-1.5 rounded-full bg-gray-100"
                    role="presentation"
                  >
                    <div
                      className="h-1.5 rounded-full bg-brand-500"
                      style={{ width: `${(row.revenue_paise / peakRevenue) * 100}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-xl border border-gray-200 bg-white">
            <header className="border-b border-gray-100 px-5 py-3">
              <h2 className="text-base font-semibold text-gray-900">Best sellers</h2>
            </header>
            <ol className="divide-y divide-gray-100">
              {report.top_products.map((product, index) => (
                <li
                  key={product.sku}
                  className="flex items-center justify-between gap-3 px-5 py-2.5 text-sm"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="w-5 shrink-0 text-xs font-semibold text-gray-400">
                      {index + 1}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-gray-900">
                        {product.product_name}
                      </span>
                      <span className="block text-xs text-gray-500">
                        {product.variant_label}
                      </span>
                    </span>
                  </span>
                  <span className="text-right">
                    <span className="block font-medium text-gray-900">
                      {product.qty_sold} sold
                    </span>
                    <span className="block text-xs text-gray-500">
                      {formatPaise(product.revenue_paise)}
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          </section>
        </div>
      )}

      <p className="text-xs text-gray-500">
        Looking for a single order?{" "}
        <Link href="/admin/orders" className="text-brand-700 hover:underline">
          Search the order queue
        </Link>
        .
      </p>
    </div>
  );
}

function Tile({
  label,
  value,
  highlight,
}: {
  label: string;
  value: string;
  highlight?: boolean;
}) {
  return (
    <div
      className={
        highlight
          ? "rounded-xl border border-brand-200 bg-brand-50 p-4"
          : "rounded-xl border border-gray-200 bg-white p-4"
      }
    >
      <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
      <p className="mt-1.5 text-xl font-bold text-gray-900">{value}</p>
    </div>
  );
}
