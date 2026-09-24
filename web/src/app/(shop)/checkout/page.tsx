import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { CheckoutFlow } from "@/components/checkout/checkout-flow";
import { Alert } from "@/components/ui/alert";
import { serverFetch } from "@/lib/api/server";
import type {
  AddressPublic,
  DeliveryOptionsPublic,
  QuotePublic,
  User,
} from "@/lib/api/types";
import { getSession } from "@/lib/auth/session";
import { env } from "@/lib/env";
import { getStoreInfo } from "@/lib/store-info";

export const metadata: Metadata = {
  title: "Checkout",
  robots: { index: false, follow: false },
};

export default async function CheckoutPage() {
  const session = await getSession();
  if (!session) redirect("/login?next=%2Fcheckout");

  // Fetched in parallel: none of these depend on each other.
  const [cart, addresses, delivery, user, store] = await Promise.all([
    serverFetch<QuotePublic>("/cart"),
    serverFetch<AddressPublic[]>("/addresses"),
    serverFetch<DeliveryOptionsPublic>("/cart/delivery-options"),
    serverFetch<User>("/auth/me"),
    getStoreInfo(),
  ]);

  if (cart.lines.length === 0) redirect("/cart");

  // Online payment needs both the shop's switch and a configured key. Without
  // both, the option is omitted entirely rather than shown as disabled.
  const onlinePaymentOffered = store.online_payment_enabled && Boolean(env.razorpayKeyId);

  return (
    <div className="container-page py-8">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">Checkout</h1>
      <p className="mt-1 text-sm text-gray-600">
        {onlinePaymentOffered
          ? "Choose where and when you want your order, then pay online or with cash at the door."
          : "Choose where and when you want your order, then pay cash when it arrives."}
      </p>

      {!cart.store_open && (
        <Alert tone="warning" title="The shop is not accepting orders right now" className="mt-6">
          {cart.blockers.find((blocker) => blocker.code === "store_closed")?.message}
        </Alert>
      )}

      <div className="mt-6">
        <CheckoutFlow
          initialCart={cart}
          addresses={addresses}
          delivery={delivery}
          user={user}
          razorpayKeyConfigured={Boolean(env.razorpayKeyId)}
          onlinePaymentOffered={onlinePaymentOffered}
        />
      </div>
    </div>
  );
}
