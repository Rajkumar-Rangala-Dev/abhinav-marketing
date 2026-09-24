import { Clock, IndianRupee, MapPin, Truck } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import {
  Bullets,
  Callout,
  ContentPage,
  FactList,
  Prose,
  Section,
} from "@/components/content/content-page";
import { STORE } from "@/lib/env";
import { formatCutoffTime, getStoreInfo, tierLabel } from "@/lib/store-info";
import { formatPaise } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Delivery area and charges",
  description:
    `Where ${STORE.name} delivers in ${STORE.city}, the delivery charge for each ` +
    "distance band, delivery slots and the daily order cutoff.",
};

/**
 * Neighbourhoods grouped by rough distance from the store. Indicative only:
 * checkout measures the real road distance to the address you enter, and that
 * is what decides the fee.
 */
const AREAS = [
  {
    band: "Close by",
    places: [
      "MVP Colony",
      "Seethammadhara",
      "Siripuram",
      "Dwaraka Nagar",
      "Asilmetta",
      "Jagadamba Junction",
      "Beach Road",
      "Maharani Peta",
    ],
  },
  {
    band: "Mid city",
    places: [
      "Gopalapatnam",
      "NAD Junction",
      "Akkayyapalem",
      "Kancharapalem",
      "Marripalem",
      "Isukathota",
      "Madhurawada",
      "Rushikonda",
    ],
  },
  {
    band: "Outer areas",
    places: [
      "Gajuwaka",
      "Anandapuram",
      "Bhimili road",
      "Sujatha Nagar",
      "Pendurthi",
      "Aganampudi",
      "Duvvada",
    ],
  },
];

export default async function DeliveryAreaPage() {
  const store = await getStoreInfo();
  const cutoff = formatCutoffTime(store.order_cutoff_time);

  return (
    <ContentPage
      title="Delivery area and charges"
      intro={
        <>
          We deliver anywhere within {store.service_radius_km} km of our{" "}
          {STORE.city} store. What you pay for delivery depends on how far you
          are, and checkout shows your exact distance and fee before you pay.
        </>
      }
    >
      <Section title="Delivery charges by distance">
        <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
          <table className="w-full text-sm">
            <caption className="sr-only">
              Delivery charge for each distance band from our store
            </caption>
            <thead className="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">
                  Distance from our store
                </th>
                <th scope="col" className="px-4 py-3 text-right font-medium">
                  Delivery charge
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {store.delivery_fee_tiers.map((tier, index) => (
                <tr key={tier.max_km}>
                  <th scope="row" className="px-4 py-3 text-left font-normal text-gray-700">
                    {tierLabel(tier, store.delivery_fee_tiers[index - 1]?.max_km ?? null)}
                  </th>
                  <td className="px-4 py-3 text-right font-semibold text-gray-900">
                    {tier.fee_paise === 0 ? "Free" : formatPaise(tier.fee_paise)}
                  </td>
                </tr>
              ))}
              <tr className="bg-gray-50">
                <th scope="row" className="px-4 py-3 text-left font-normal text-gray-700">
                  Beyond {store.service_radius_km} km
                </th>
                <td className="px-4 py-3 text-right text-gray-500">Not serviceable</td>
              </tr>
            </tbody>
          </table>
        </div>

        {store.free_delivery_threshold_paise ? (
          <Callout title="Free delivery">
            <p>
              Delivery is free on orders above{" "}
              {formatPaise(store.free_delivery_threshold_paise)}, at any distance
              inside our service area. The cart tells you how much more to add.
            </p>
          </Callout>
        ) : null}

        <Prose>
          The minimum order is {formatPaise(store.min_order_paise)} before
          delivery. Distances are measured from our store to your delivery
          address, so a fee only becomes final once you have picked an address at
          checkout.
        </Prose>
      </Section>

      <Section title="Areas we cover">
        <Prose>
          These are the neighbourhoods we deliver to most often, grouped roughly
          by distance. The list is not exhaustive: if your address is within{" "}
          {store.service_radius_km} km, we deliver there.
        </Prose>
        <div className="grid gap-4 sm:grid-cols-3">
          {AREAS.map((area) => (
            <div
              key={area.band}
              className="rounded-xl border border-gray-200 bg-white p-4"
            >
              <h3 className="flex items-center gap-2 font-semibold text-gray-900">
                <MapPin className="h-4 w-4 text-brand-600" aria-hidden="true" />
                {area.band}
              </h3>
              <ul className="mt-2 space-y-1 text-sm text-gray-600">
                {area.places.map((place) => (
                  <li key={place}>{place}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <Callout title="Not sure whether we reach you?">
          <p>
            Add your address at checkout. We check it against our{" "}
            {store.service_radius_km} km radius and tell you immediately, before
            you pay anything. Nothing is charged if we cannot deliver.
          </p>
        </Callout>
      </Section>

      <Section title="Delivery slots and cutoff">
        <FactList
          items={[
            {
              label: "Order cutoff",
              value: `${cutoff} each day`,
            },
            {
              label: "Earliest delivery",
              value: store.same_day_delivery
                ? "Same day, if you order before the cutoff"
                : `Next day, if you order before ${cutoff}`,
            },
            {
              label: "Slots you can pick",
              value: (
                <ul className="space-y-1">
                  {store.delivery_slots.map((slot) => (
                    <li key={slot.key}>{slot.label}</li>
                  ))}
                </ul>
              ),
            },
            {
              label: "How far ahead you can book",
              value: `Up to ${store.max_delivery_days_ahead} days`,
            },
          ]}
        />
        <Prose>
          Orders placed after {cutoff} roll on to the following day&apos;s
          slots. We deliver every day of the week, including Sundays.
        </Prose>
      </Section>

      <Section title="On the day">
        <Bullets
          items={[
            "You will get an email when we accept your order, when it goes out for delivery, and when it is delivered.",
            "Your order page shows a live timeline, so you can check where things stand at any point.",
            "Our delivery person calls before arriving. Please keep the phone number on the order reachable.",
            "If nobody is available, we try once more in the same slot and then call you to rearrange.",
          ]}
        />
      </Section>

      <Section title="How you can pay">
        <div className="grid gap-4 sm:grid-cols-2">
          {/* Omitted entirely when the shop does not take card and UPI, rather
           * than described as unavailable, which reads as a fault. */}
          {store.online_payment_enabled && (
            <div className="rounded-xl border border-gray-200 bg-white p-4">
              <IndianRupee className="h-5 w-5 text-brand-600" aria-hidden="true" />
              <h3 className="mt-2 font-semibold text-gray-900">Pay online</h3>
              <p className="mt-1 text-sm text-gray-600">
                UPI, cards and netbanking through Razorpay. Your order is confirmed as
                soon as the payment succeeds.
              </p>
            </div>
          )}
          <div className="rounded-xl border border-gray-200 bg-white p-4">
            <Truck className="h-5 w-5 text-brand-600" aria-hidden="true" />
            <h3 className="mt-2 font-semibold text-gray-900">Cash on delivery</h3>
            <p className="mt-1 text-sm text-gray-600">
              {store.cod_enabled
                ? `Pay our delivery person at your door${
                    store.cod_max_order_paise
                      ? `, on orders up to ${formatPaise(store.cod_max_order_paise)}`
                      : ""
                  }. Exact change helps.`
                : "Cash on delivery is temporarily unavailable."}
            </p>
          </div>
        </div>
      </Section>

      <Section title="If something is wrong">
        <Prose>
          Check the item at the door. If anything is damaged, short or not fresh,
          tell the delivery person or call us the same day and we will refund or
          replace it. The details are in our{" "}
          <Link
            href="/refund-policy"
            className="font-medium text-brand-700 hover:underline"
          >
            cancellation and refund policy
          </Link>
          .
        </Prose>
      </Section>

      <div className="flex flex-wrap gap-3">
        <Link
          href="/products"
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5
            text-sm font-semibold text-white hover:bg-brand-700 focus-visible:outline
            focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-700"
        >
          <Clock className="h-4 w-4" aria-hidden="true" />
          Order before {cutoff}
        </Link>
        <Link
          href="/contact"
          className="inline-flex items-center gap-2 rounded-lg border border-gray-300
            bg-white px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
        >
          Ask about your area
        </Link>
      </div>
    </ContentPage>
  );
}
