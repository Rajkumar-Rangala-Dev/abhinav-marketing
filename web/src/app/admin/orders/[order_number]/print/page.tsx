import { notFound } from "next/navigation";

import { ApiError } from "@/lib/api/client";
import { serverFetch } from "@/lib/api/server";
import type { OrderDetail, SettingsAdmin } from "@/lib/api/types";
import { formatPaise, formatUnit } from "@/lib/utils";

import { PrintTrigger } from "./print-trigger";

export const metadata = { title: "Packing slip", robots: { index: false, follow: false } };

interface PageProps {
  params: Promise<{ order_number: string }>;
}

/**
 * Packing slip.
 *
 * Deliberately plain: black on white, big quantities, and the phone number where
 * the delivery person will look for it. Printed on whatever is in the shop.
 */
export default async function PackingSlipPage({ params }: PageProps) {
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

  const settings = await serverFetch<SettingsAdmin>("/admin/settings").catch(() => null);

  return (
    <div className="mx-auto max-w-2xl bg-white p-8 text-black print:p-0">
      <PrintTrigger />

      <div className="flex items-start justify-between border-b-2 border-black pb-4">
        <div>
          <h1 className="text-xl font-bold">{settings?.store_name ?? "Abhinav Marketing"}</h1>
          <p className="text-xs">{settings?.store_address}</p>
          <p className="text-xs">{settings?.store_phone}</p>
        </div>
        <div className="text-right">
          <p className="font-mono text-lg font-bold">{order.order_number}</p>
          <p className="text-xs">
            {new Date(order.created_at).toLocaleString("en-IN", {
              day: "numeric",
              month: "short",
              year: "numeric",
              hour: "numeric",
              minute: "2-digit",
            })}
          </p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-6 text-sm">
        <div>
          <p className="text-xs font-bold uppercase">Deliver to</p>
          <p className="mt-1 font-semibold">{order.contact_name}</p>
          <p>{order.address_one_line}</p>
          <p className="mt-1 font-semibold">{order.contact_phone}</p>
        </div>
        <div>
          <p className="text-xs font-bold uppercase">When</p>
          <p className="mt-1 font-semibold">
            {new Date(`${order.delivery_date}T00:00:00`).toLocaleDateString("en-IN", {
              weekday: "long",
              day: "numeric",
              month: "long",
            })}
          </p>
          <p>{order.delivery_slot_label}</p>
          {typeof order.distance_km === "number" && (
            <p className="text-xs">{order.distance_km.toFixed(1)} km from the store</p>
          )}
        </div>
      </div>

      <table className="mt-6 w-full border-collapse text-sm">
        <thead>
          <tr className="border-b-2 border-black text-left">
            <th className="py-1.5">Item</th>
            <th className="py-1.5">Pack</th>
            <th className="py-1.5 text-center">Qty</th>
            <th className="py-1.5 text-right">Amount</th>
          </tr>
        </thead>
        <tbody>
          {(order.items ?? []).map((item) => (
            <tr key={item.id} className="border-b border-gray-300">
              <td className="py-2">
                <span className="font-medium">{item.product_name}</span>
                <span className="block font-mono text-xs">{item.sku}</span>
              </td>
              <td className="py-2">
                {item.variant_label}
                <span className="block text-xs">
                  {formatUnit(item.unit, item.unit_value)}
                </span>
              </td>
              <td className="py-2 text-center text-lg font-bold">{item.qty}</td>
              <td className="py-2 text-right">{formatPaise(item.line_total_paise)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="text-sm">
          <tr>
            <td colSpan={3} className="pt-2 text-right">
              Subtotal
            </td>
            <td className="pt-2 text-right">{formatPaise(order.subtotal_paise)}</td>
          </tr>
          <tr>
            <td colSpan={3} className="text-right">
              Delivery
            </td>
            <td className="text-right">
              {order.delivery_fee_paise === 0 ? "Free" : formatPaise(order.delivery_fee_paise)}
            </td>
          </tr>
          <tr className="border-t-2 border-black">
            <td colSpan={3} className="pt-2 text-right text-base font-bold">
              Total
            </td>
            <td className="pt-2 text-right text-base font-bold">
              {formatPaise(order.total_paise)}
            </td>
          </tr>
        </tfoot>
      </table>

      <div className="mt-6 border-2 border-black p-3 text-center">
        {order.payment_method === "cod" ? (
          <p className="text-lg font-bold">
            COLLECT {formatPaise(order.total_paise)} IN CASH
          </p>
        ) : (
          <p className="text-lg font-bold">PAID ONLINE - COLLECT NOTHING</p>
        )}
      </div>

      {order.customer_note && (
        <div className="mt-4 border border-black p-3 text-sm">
          <p className="text-xs font-bold uppercase">Note from the customer</p>
          <p className="mt-1">{order.customer_note}</p>
        </div>
      )}

      <p className="mt-8 text-center text-xs">
        Thank you for shopping with {settings?.store_name ?? "Abhinav Marketing"}. Any problem
        with your order, call {settings?.store_phone} the same day and we will put it right.
      </p>
    </div>
  );
}
