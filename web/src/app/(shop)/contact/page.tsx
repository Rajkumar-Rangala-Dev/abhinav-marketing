import { Clock, Mail, MapPin, MessageCircle, Phone } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Callout, ContentPage, FactList, Prose, Section } from "@/components/content/content-page";
import { STORE } from "@/lib/env";
import { formatCutoffTime, getStoreInfo } from "@/lib/store-info";

export const metadata: Metadata = {
  title: "Contact us",
  description:
    `Reach ${STORE.name} in ${STORE.city} by phone, WhatsApp or email for orders, ` +
    "delivery questions and bulk enquiries.",
};

export default async function ContactPage() {
  const store = await getStoreInfo();
  const telHref = `tel:${store.store_phone.replace(/\s/g, "")}`;
  const whatsappDigits = store.store_whatsapp?.replace(/\D/g, "");

  return (
    <ContentPage
      title="Contact us"
      intro={
        <>
          Call or write to us about an order, a delivery, a refund or a bulk
          enquiry. A real person answers, and it is usually quickest by phone.
        </>
      }
    >
      <Section title="Reach us">
        <FactList
          items={[
            {
              label: "Phone",
              value: (
                <a href={telHref} className="font-medium text-brand-700 hover:underline">
                  {store.store_phone}
                </a>
              ),
            },
            ...(whatsappDigits
              ? [
                  {
                    label: "WhatsApp",
                    value: (
                      <a
                        href={`https://wa.me/${whatsappDigits}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-medium text-brand-700 hover:underline"
                      >
                        {store.store_whatsapp}
                      </a>
                    ),
                  },
                ]
              : []),
            {
              label: "Email",
              value: (
                <a
                  href={`mailto:${store.store_email}`}
                  className="font-medium text-brand-700 hover:underline"
                >
                  {store.store_email}
                </a>
              ),
            },
            {
              label: "Registered address",
              value: store.store_address,
            },
            {
              label: "Service area",
              value: `Within ${store.service_radius_km} km of our ${STORE.city} store`,
            },
            {
              label: "Order cutoff",
              value: `${formatCutoffTime(store.order_cutoff_time)} for next-day delivery`,
            },
          ]}
        />
      </Section>

      <Section title="When we are reachable">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-xl border border-gray-200 bg-white p-4">
            <Phone className="h-5 w-5 text-brand-600" aria-hidden="true" />
            <h3 className="mt-2 font-semibold text-gray-900">Phone and WhatsApp</h3>
            <p className="mt-1 text-sm text-gray-600">
              7:00 AM to 8:30 PM, all seven days. Fastest for anything about a
              delivery happening today.
            </p>
          </div>
          <div className="rounded-xl border border-gray-200 bg-white p-4">
            <Mail className="h-5 w-5 text-brand-600" aria-hidden="true" />
            <h3 className="mt-2 font-semibold text-gray-900">Email</h3>
            <p className="mt-1 text-sm text-gray-600">
              We reply within one working day. Best for refund queries and bulk
              or institutional enquiries where you need it in writing.
            </p>
          </div>
        </div>
      </Section>

      <Section title="About a specific order">
        <Callout title="Have your order number ready">
          <p>
            It looks like <span className="font-mono">AM-2026-000123</span> and is on
            your confirmation email and your{" "}
            <Link href="/orders" className="font-medium underline">
              order history
            </Link>
            . Quoting it saves us both a few minutes.
          </p>
        </Callout>
        <Prose>
          Every order page shows a live delivery timeline, so you can usually see
          where an order stands without calling. If an order has not been
          accepted yet you can cancel it yourself from that page.
        </Prose>
      </Section>

      <Section title="Bulk and business orders">
        <Prose>
          We supply restaurants, canteens, hostels and event caterers in{" "}
          {STORE.city} with mushrooms, corn and dairy on standing weekly orders.
          Call{" "}
          <a href={telHref} className="font-medium text-brand-700 hover:underline">
            {store.store_phone}
          </a>{" "}
          or email{" "}
          <a
            href={`mailto:${store.store_email}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_email}
          </a>{" "}
          with the quantities and how often you need them, and we will quote you.
        </Prose>
      </Section>

      <Section title="Complaints and escalation">
        <Prose>
          If something went wrong and the first conversation did not fix it, email{" "}
          <a
            href={`mailto:${store.store_email}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_email}
          </a>{" "}
          with your order number and the word &ldquo;escalation&rdquo; in the
          subject. The owner reads that inbox. Our{" "}
          <Link
            href="/refund-policy"
            className="font-medium text-brand-700 hover:underline"
          >
            cancellation and refund policy
          </Link>{" "}
          sets out what you are entitled to and how long a refund takes.
        </Prose>
      </Section>

      <Section title="Find us">
        <div className="flex items-start gap-3 rounded-xl border border-gray-200 bg-white p-4">
          <MapPin className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" aria-hidden="true" />
          <div className="text-sm text-gray-700">
            <p className="font-medium text-gray-900">{store.store_name}</p>
            <p className="mt-1">{store.store_address}</p>
            <a
              href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
                `${store.store_name}, ${store.store_address}`,
              )}`}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 inline-block font-medium text-brand-700 hover:underline"
            >
              Open in Google Maps
            </a>
          </div>
        </div>
        <Prose>
          We are a delivery business rather than a walk-in shop, so please call
          before visiting.
        </Prose>
      </Section>

      <div className="flex flex-wrap gap-3">
        <a
          href={telHref}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5
            text-sm font-semibold text-white hover:bg-brand-700 focus-visible:outline
            focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-700"
        >
          <Phone className="h-4 w-4" aria-hidden="true" />
          Call {store.store_phone}
        </a>
        {whatsappDigits ? (
          <a
            href={`https://wa.me/${whatsappDigits}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-lg border border-gray-300
              bg-white px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
          >
            <MessageCircle className="h-4 w-4" aria-hidden="true" />
            Message on WhatsApp
          </a>
        ) : null}
        <Link
          href="/products"
          className="inline-flex items-center gap-2 rounded-lg border border-gray-300
            bg-white px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-50"
        >
          <Clock className="h-4 w-4" aria-hidden="true" />
          Start an order
        </Link>
      </div>
    </ContentPage>
  );
}
