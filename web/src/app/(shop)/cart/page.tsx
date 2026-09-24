import type { Metadata } from "next";

import { CartView } from "@/components/shop/cart-view";
import { getSession } from "@/lib/auth/session";

export const metadata: Metadata = {
  title: "Your cart",
  robots: { index: false, follow: true },
};

export default async function CartPage() {
  const session = await getSession();

  return (
    <div className="container-page py-8">
      <h1 className="mb-6 text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">
        Your cart
      </h1>

      {/* Signed in, the server cart is authoritative; otherwise the browser cart
          is priced by the API without being saved. */}
      <CartView signedIn={Boolean(session)} />
    </div>
  );
}
