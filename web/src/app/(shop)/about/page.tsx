import { Leaf, Package, ShieldCheck, Truck } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Bullets, ContentPage, Prose, Section } from "@/components/content/content-page";
import { STORE } from "@/lib/env";
import { formatCutoffTime, getStoreInfo } from "@/lib/store-info";
import { formatPaise } from "@/lib/utils";

export const metadata: Metadata = {
  title: "About us",
  description:
    `${STORE.name} delivers farm-fresh mushrooms, sweet corn and dairy across ` +
    `${STORE.city}, within ${STORE.radiusKm} km of our store.`,
};

const PROMISES = [
  {
    icon: Leaf,
    title: "Picked for the day it is sold",
    body:
      "Mushrooms and corn come in from growers around Visakhapatnam and go out " +
      "the same cycle. Nothing sits in a warehouse waiting for demand.",
  },
  {
    icon: Truck,
    title: "A delivery window you choose",
    body:
      "Pick a morning or evening slot at checkout. We deliver in that window " +
      "rather than asking you to wait at home all day.",
  },
  {
    icon: Package,
    title: "Weighed and priced by the pack",
    body:
      "Every pack size has its own price on the product page. The total you see " +
      "at checkout is the total you pay, delivery included.",
  },
  {
    icon: ShieldCheck,
    title: "Pay how you like",
    body:
      "UPI, cards and netbanking through Razorpay, or cash to the delivery " +
      "person at your door. No wallet to load up first.",
  },
];

export default async function AboutPage() {
  const store = await getStoreInfo();
  const cutoff = formatCutoffTime(store.order_cutoff_time);

  return (
    <ContentPage
      title={`About ${store.store_name}`}
      intro={
        <>
          We are a fresh produce and dairy delivery business in {STORE.city}, Andhra
          Pradesh. We sell mushrooms, sweet corn, milk, curd, paneer, ghee and butter,
          and we bring them to homes within {store.service_radius_km} km of our store.
        </>
      }
    >
      <Section title="What we do">
        <Prose>
          Fresh mushrooms and good dairy are surprisingly hard to buy well in a
          city. The mushrooms in a general store have often travelled for days,
          and the milk aisle runs out by the time most people finish work. We
          buy in small, frequent lots from growers and dairies close to{" "}
          {STORE.city}, and we deliver on a schedule instead of keeping stock
          sitting on a shelf.
        </Prose>
        <Prose>
          Order before {cutoff} and we deliver the next morning or evening,
          whichever slot you pick. The minimum order is{" "}
          {formatPaise(store.min_order_paise)}
          {store.free_delivery_threshold_paise
            ? `, and delivery is free above ${formatPaise(store.free_delivery_threshold_paise)}`
            : ""}
          .
        </Prose>
      </Section>

      <Section title="How we work">
        <ul className="grid gap-4 sm:grid-cols-2">
          {PROMISES.map((promise) => (
            <li
              key={promise.title}
              className="rounded-xl border border-gray-200 bg-white p-4 shadow-card"
            >
              <promise.icon
                className="h-6 w-6 text-brand-600"
                aria-hidden="true"
              />
              <h3 className="mt-3 font-semibold text-gray-900">{promise.title}</h3>
              <p className="mt-1 text-sm leading-relaxed text-gray-600">{promise.body}</p>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="What we sell">
        <Bullets
          items={[
            <>
              <strong className="font-medium text-gray-900">Mushrooms</strong> — button
              and oyster, in retail packs and bulk trays for kitchens.
            </>,
            <>
              <strong className="font-medium text-gray-900">Sweet corn</strong> — cobs
              and cleaned kernels.
            </>,
            <>
              <strong className="font-medium text-gray-900">Milk and dairy</strong> —
              full cream and toned milk, curd, paneer and buttermilk.
            </>,
            <>
              <strong className="font-medium text-gray-900">Ghee and butter</strong> —
              cow ghee and table butter.
            </>,
            <>
              <strong className="font-medium text-gray-900">Combo boxes</strong> — a
              week of staples at a lower price than buying each pack.
            </>,
          ]}
        />
        <Prose>
          <Link href="/products" className="font-medium text-brand-700 hover:underline">
            Browse everything we stock today
          </Link>
          . Stock counts on the product pages are live, so if something shows as
          sold out it genuinely is.
        </Prose>
      </Section>

      <Section title="Where we deliver">
        <Prose>
          We cover {store.service_radius_km} km around our {STORE.city} store,
          which takes in MVP Colony, Seethammadhara, Dwaraka Nagar, Gajuwaka,
          Madhurawada and most areas in between. Our{" "}
          <Link
            href="/delivery-area"
            className="font-medium text-brand-700 hover:underline"
          >
            delivery area page
          </Link>{" "}
          lists the delivery charge for each distance band, and checkout tells
          you your exact distance and fee before you pay.
        </Prose>
      </Section>

      <Section title="Talk to us">
        <Prose>
          Questions about an order, a bulk enquiry for a restaurant or hostel, or
          produce you would like us to stock: reach us on{" "}
          <a
            href={`tel:${store.store_phone.replace(/\s/g, "")}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_phone}
          </a>{" "}
          or{" "}
          <a
            href={`mailto:${store.store_email}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_email}
          </a>
          . Full details are on our{" "}
          <Link href="/contact" className="font-medium text-brand-700 hover:underline">
            contact page
          </Link>
          .
        </Prose>
      </Section>
    </ContentPage>
  );
}
