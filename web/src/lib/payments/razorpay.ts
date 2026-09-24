"use client";

/**
 * Razorpay Checkout, loaded on demand.
 *
 * The script is only fetched when a customer actually chooses to pay online, so
 * everyone else does not carry it. Success and failure are both resolved as
 * values rather than thrown, because a customer closing the modal is a normal
 * outcome, not an error.
 */

const SCRIPT_URL = "https://checkout.razorpay.com/v1/checkout.js";
const SCRIPT_ID = "razorpay-checkout-js";

export interface RazorpayCheckoutParams {
  razorpay_order_id: string;
  razorpay_key_id: string;
  amount_paise: number;
  currency: string;
  name: string;
  description: string;
  prefill_name: string;
  prefill_email: string;
  prefill_contact: string;
  /** Optional, because the API marks it optional in its schema. */
  notes?: Record<string, string>;
}

export interface RazorpaySuccess {
  outcome: "paid";
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

export interface RazorpayDismissed {
  outcome: "dismissed";
}

export interface RazorpayFailed {
  outcome: "failed";
  code?: string;
  description: string;
}

export type RazorpayResult = RazorpaySuccess | RazorpayDismissed | RazorpayFailed;

interface RazorpayInstance {
  open: () => void;
  on: (event: string, handler: (response: unknown) => void) => void;
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayInstance;
  }
}

export function loadRazorpay(): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  if (window.Razorpay) return Promise.resolve(true);

  return new Promise((resolve) => {
    const existing = document.getElementById(SCRIPT_ID) as HTMLScriptElement | null;
    if (existing) {
      existing.addEventListener("load", () => resolve(Boolean(window.Razorpay)));
      existing.addEventListener("error", () => resolve(false));
      return;
    }

    const script = document.createElement("script");
    script.id = SCRIPT_ID;
    script.src = SCRIPT_URL;
    script.async = true;
    script.onload = () => resolve(Boolean(window.Razorpay));
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export async function openRazorpayCheckout(
  params: RazorpayCheckoutParams,
): Promise<RazorpayResult> {
  const ready = await loadRazorpay();
  // Captured now: narrowing on window.Razorpay is lost inside the Promise below.
  const RazorpayConstructor = window.Razorpay;
  if (!ready || !RazorpayConstructor) {
    return {
      outcome: "failed",
      description:
        "We could not open the payment window. Please check your connection, or choose cash on delivery.",
    };
  }

  return new Promise<RazorpayResult>((resolve) => {
    let settled = false;
    const settle = (result: RazorpayResult) => {
      if (settled) return;
      settled = true;
      resolve(result);
    };

    const checkout = new RazorpayConstructor({
      key: params.razorpay_key_id,
      order_id: params.razorpay_order_id,
      amount: params.amount_paise,
      currency: params.currency,
      name: params.name,
      description: params.description,
      image: "/icon.png",
      prefill: {
        name: params.prefill_name,
        email: params.prefill_email,
        contact: params.prefill_contact,
      },
      notes: params.notes ?? {},
      theme: { color: "#16a34a" },
      // UPI first: it is how most customers in Visakhapatnam pay.
      config: {
        display: {
          preferences: { show_default_blocks: true },
        },
      },
      handler: (response: unknown) => {
        const payload = response as {
          razorpay_order_id?: string;
          razorpay_payment_id?: string;
          razorpay_signature?: string;
        };

        if (
          !payload.razorpay_order_id ||
          !payload.razorpay_payment_id ||
          !payload.razorpay_signature
        ) {
          settle({
            outcome: "failed",
            description: "The payment response was incomplete. Please contact the store.",
          });
          return;
        }

        settle({
          outcome: "paid",
          razorpay_order_id: payload.razorpay_order_id,
          razorpay_payment_id: payload.razorpay_payment_id,
          razorpay_signature: payload.razorpay_signature,
        });
      },
      modal: {
        ondismiss: () => settle({ outcome: "dismissed" }),
        escape: true,
        confirm_close: true,
      },
    });

    checkout.on("payment.failed", (response: unknown) => {
      const error = (response as { error?: { code?: string; description?: string } }).error;
      settle({
        outcome: "failed",
        code: error?.code,
        description:
          error?.description ?? "The payment did not go through. Please try again.",
      });
    });

    checkout.open();
  });
}
