import { BadgeCheck, Clock, IndianRupee, Truck } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { Reveal } from "@/components/motion/reveal";
import { CategoryNav } from "@/components/shop/category-nav";
import { ProductGrid } from "@/components/shop/product-grid";
import { buttonStyles } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ProductGridSkeleton } from "@/components/ui/skeleton";
import { getCategories, getFeaturedProducts } from "@/lib/api/catalog";
import type { StoreInfo } from "@/lib/api/types";
import { STORE } from "@/lib/env";
import { formatCutoffTime, getStoreInfo } from "@/lib/store-info";
import { formatPaise } from "@/lib/utils";

export const revalidate = 60;

export default async function HomePage() {
  // One cached read, passed down, rather than each section fetching its own.
  const store = await getStoreInfo();

  return (
    <>
      <Hero store={store} />
      <section className="container-page py-10">
        <Suspense fallback={<div className="h-10 rounded-lg bg-gray-100" />}>
          <Categories />
        </Suspense>
      </section>
      <section className="container-page pb-4">
        <div className="mb-5 flex items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-gray-900">
              Fresh picks today
            </h2>
            <p className="mt-1 text-sm text-gray-600">
              Packed this morning and delivered to your door.
            </p>
          </div>
          <Link
            href="/products"
            className="shrink-0 text-sm font-medium text-brand-700 hover:underline"
          >
            View all
          </Link>
        </div>
        <Suspense fallback={<ProductGridSkeleton />}>
          <Featured />
        </Suspense>
      </section>
      <ValueProps store={store} />
    </>
  );
}

function Hero({ store }: { store: StoreInfo }) {
  return (
    <section className="relative overflow-hidden border-b border-gray-200 bg-gradient-to-br from-brand-50 via-white to-accent-50">
      {/* Decorative depth layers. They drift at different rates as the page
       * scrolls, which reads as parallax without any imagery to download.
       * aria-hidden because they carry no meaning. */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <div className="am-parallax-slow absolute -left-24 -top-24 h-72 w-72 rounded-full bg-brand-200/40 blur-3xl" />
        <div className="am-parallax-fast absolute -right-16 top-10 h-80 w-80 rounded-full bg-accent-200/40 blur-3xl" />
        <div className="am-parallax-slow absolute -bottom-20 left-1/3 h-64 w-64 rounded-full bg-brand-100/50 blur-3xl" />
      </div>

      <div className="container-page relative py-12 sm:py-16">
        <div className="am-reveal max-w-2xl">
          {store.free_delivery_threshold_paise ? (
            <p className="inline-flex items-center gap-1.5 rounded-full bg-brand-100 px-3 py-1 text-xs font-semibold text-brand-800">
              <Truck className="h-3.5 w-3.5" aria-hidden="true" />
              Free delivery on orders above{" "}
              {formatPaise(store.free_delivery_threshold_paise)}
            </p>
          ) : null}
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-gray-900 sm:text-5xl">
            Farm-fresh mushrooms, corn and dairy in {STORE.city}
          </h1>
          <p className="mt-4 text-lg text-gray-600">
            Order by {formatCutoffTime(store.order_cutoff_time)} and we deliver tomorrow
            morning, anywhere within {store.service_radius_km} km.{" "}
            {store.online_payment_enabled
              ? "Pay online or with cash at your door."
              : "Pay with cash at your door."}
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/products" className={buttonStyles({ size: "lg" })}>
              Start shopping
            </Link>
            <Link
              href="/products?category=milk-dairy"
              className={buttonStyles({ variant: "outline", size: "lg" })}
            >
              Today&apos;s milk &amp; dairy
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

async function Categories() {
  const categories = await getCategories().catch(() => []);
  if (categories.length === 0) return null;

  return (
    <>
      <h2 className="mb-4 text-2xl font-bold tracking-tight text-gray-900">
        Shop by category
      </h2>
      <CategoryNav categories={categories} />
    </>
  );
}

async function Featured() {
  try {
    const products = await getFeaturedProducts(8);
    if (products.length === 0) {
      return (
        <EmptyState
          title="Nothing featured right now"
          description="Browse the full catalog to see everything we have in stock today."
          action={{ label: "Browse all products", href: "/products" }}
        />
      );
    }
    return <ProductGrid products={products} />;
  } catch {
    return (
      <EmptyState
        title="We could not load products"
        description="Please refresh the page. If this keeps happening, give us a call and we will take your order over the phone."
        action={{ label: "Try again", href: "/" }}
      />
    );
  }
}

function valueProps(onlinePayment: boolean) {
  return [
    {
      icon: BadgeCheck,
      title: "Picked the same day",
      body: "Mushrooms and greens are harvested in the morning and packed within hours.",
    },
    {
      icon: Clock,
      title: "Choose your slot",
      body: "Morning 7-10 AM or evening 5-8 PM, whichever suits your kitchen.",
    },
    {
      icon: IndianRupee,
      // Only promise what the shop currently accepts.
      title: onlinePayment ? "Pay how you like" : "Pay at your door",
      body: onlinePayment
        ? "UPI, card and netbanking through Razorpay, or cash when we hand it over."
        : "Cash on delivery, paid to our delivery person when your order arrives.",
    },
    {
      icon: Truck,
      title: "Across the city",
      body: `Every address within ${STORE.radiusKm} km of our store, checked at checkout.`,
    },
  ];
}

function ValueProps({ store }: { store: StoreInfo }) {
  return (
    <section className="container-page py-14">
      <ul className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {valueProps(store.online_payment_enabled).map(({ icon: Icon, title, body }, index) => (
          <Reveal
            key={title}
            as="li"
            order={index}
            className="rounded-xl border border-gray-200 bg-white p-5 shadow-card
              transition-shadow duration-300 hover:shadow-card-hover"
          >
            <Icon className="h-6 w-6 text-brand-600" aria-hidden="true" />
            <h3 className="mt-3 text-sm font-semibold text-gray-900">{title}</h3>
            <p className="mt-1 text-sm text-gray-600">{body}</p>
          </Reveal>
        ))}
      </ul>
    </section>
  );
}
