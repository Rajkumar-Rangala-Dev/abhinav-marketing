import { Toaster } from "sonner";

import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { CartMerger } from "@/components/shop/cart-merger";
import { getCurrentUser } from "@/lib/auth/session";
import { CartProvider } from "@/lib/cart/cart-context";

export default async function ShopLayout({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser();

  return (
    <CartProvider>
      {/* Signing in should not lose the cart a visitor built beforehand. */}
      <CartMerger signedIn={Boolean(user)} />

      <a href="#main" className="skip-link">
        Skip to main content
      </a>
      <div className="flex min-h-screen flex-col">
        <SiteHeader user={user} />
        <main id="main" className="flex-1">
          {children}
        </main>
        <SiteFooter />
      </div>
      <Toaster position="bottom-center" richColors closeButton />
    </CartProvider>
  );
}
