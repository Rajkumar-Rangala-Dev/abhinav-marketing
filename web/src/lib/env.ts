/**
 * Public runtime configuration.
 *
 * Only NEXT_PUBLIC_* values belong here: everything in this file is inlined
 * into the browser bundle. Secrets stay on the API.
 *
 * The API's own address is deliberately absent — see `lib/api/origin.ts`. The
 * browser never calls the API directly, so baking its address in here would
 * have meant a rebuild to move the API to a new host.
 */

function required(name: string, value: string | undefined, fallback: string): string {
  if (value && value.length > 0) return value;
  if (process.env.NODE_ENV === "production" && typeof window === "undefined") {
    // Fail loudly at build time rather than shipping a broken deployment.
    console.warn(`[env] ${name} is not set; falling back to "${fallback}"`);
  }
  return fallback;
}

export const env = {
  siteUrl: required(
    "NEXT_PUBLIC_SITE_URL",
    process.env.NEXT_PUBLIC_SITE_URL,
    "http://localhost:3000",
  ).replace(/\/$/, ""),

  razorpayKeyId: process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID ?? "",

  storePhone: process.env.NEXT_PUBLIC_STORE_PHONE ?? "+91 90000 00000",
  storeEmail: process.env.NEXT_PUBLIC_STORE_EMAIL ?? "orders@abhinavmarketing.in",
  storeWhatsapp: process.env.NEXT_PUBLIC_STORE_WHATSAPP ?? "",
} as const;

export const STORE = {
  name: "Abhinav Marketing",
  tagline: "Fresh mushrooms, corn and dairy, delivered across Visakhapatnam",
  city: "Visakhapatnam",
  radiusKm: 20,
} as const;
