/**
 * Public store settings, read from the API.
 *
 * The delivery-area and policy pages must quote the same delivery fees, minimum
 * order and cutoff time that checkout actually charges. Those values are
 * admin-editable, so the pages read them from `GET /store` rather than
 * hard-coding numbers that would drift the first time the owner changes a tier.
 *
 * If the API is unreachable the pages still render with the values the API ships
 * as defaults. That keeps a build (and Razorpay's policy-page review) from
 * failing because the backend happened to be down.
 */

import { apiFetch } from "@/lib/api/client";
import type { StoreInfo } from "@/lib/api/types";
import { env, STORE } from "@/lib/env";

/** Mirrors the API's own defaults in `app/models/settings.py`. */
export const FALLBACK_STORE_INFO: StoreInfo = {
  store_name: STORE.name,
  store_phone: env.storePhone,
  store_email: env.storeEmail,
  store_address: "Visakhapatnam, Andhra Pradesh 530013",
  store_whatsapp: env.storeWhatsapp || null,
  service_radius_km: STORE.radiusKm,
  min_order_paise: 20000,
  free_delivery_threshold_paise: 80000,
  delivery_fee_tiers: [
    { max_km: 5, fee_paise: 2000, label: "Up to 5 km" },
    { max_km: 10, fee_paise: 4000, label: "5 to 10 km" },
    { max_km: 20, fee_paise: 6000, label: "10 to 20 km" },
  ],
  delivery_slots: [
    { key: "morning", label: "Morning 7 AM - 10 AM", start: "07:00", end: "10:00" },
    { key: "evening", label: "Evening 5 PM - 8 PM", start: "17:00", end: "20:00" },
  ],
  order_cutoff_time: "20:00:00",
  same_day_delivery: false,
  max_delivery_days_ahead: 7,
  cod_enabled: true,
  online_payment_enabled: true,
  cod_max_order_paise: 500000,
  is_store_open: true,
  closed_message: null,
  announcement: null,
};

/**
 * Fetch the public store settings, cached for five minutes.
 *
 * Never throws: content pages are the last thing that should 500.
 */
export async function getStoreInfo(): Promise<StoreInfo> {
  try {
    return await apiFetch<StoreInfo>("/store", {
      revalidate: 300,
      tags: ["store-info"],
    });
  } catch {
    return FALLBACK_STORE_INFO;
  }
}

/** "8:00 PM" from the API's "20:00:00". */
export function formatCutoffTime(value: string): string {
  const [rawHours, rawMinutes] = value.split(":");
  const hours = Number(rawHours);
  const minutes = Number(rawMinutes ?? 0);
  const suffix = hours >= 12 ? "PM" : "AM";
  const display = hours % 12 === 0 ? 12 : hours % 12;
  return `${display}:${String(minutes).padStart(2, "0")} ${suffix}`;
}

/** "Up to 5 km" when the admin left the label blank. */
export function tierLabel(
  tier: StoreInfo["delivery_fee_tiers"][number],
  previousMaxKm: number | null,
): string {
  if (tier.label) return tier.label;
  if (previousMaxKm === null) return `Up to ${tier.max_km} km`;
  return `${previousMaxKm} to ${tier.max_km} km`;
}
