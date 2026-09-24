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
import { getStoreInfo } from "@/lib/store-info";
import { formatPaise } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Cancellation and refund policy",
  description:
    `How to cancel an order with ${STORE.name}, when you get a refund, and how ` +
    "long refunds take to reach your account.",
};

const LAST_UPDATED = "15 September 2026";

export default async function RefundPolicyPage() {
  const store = await getStoreInfo();

  return (
    <ContentPage
      title="Cancellation and refund policy"
      updatedAt={LAST_UPDATED}
      intro={
        <>
          We sell fresh food, so this policy is written around that: you can
          cancel freely until we start packing, and if anything arrives wrong we
          replace or refund it the same day.
        </>
      }
    >
      <Section title="The short version" id="summary">
        <Callout>
          <Bullets
            items={[
              "Cancel yourself, free, any time before we accept the order.",
              "Once we have accepted it, call us and we will cancel it if it has not gone out.",
              "Something damaged, short or not fresh? Tell us the same day for a refund or replacement.",
              "Online refunds reach your account in 5 to 7 working days. Cash orders are refunded by UPI or bank transfer.",
            ]}
          />
        </Callout>
      </Section>

      <Section title="Cancelling an order" id="cancelling">
        <Prose>
          Open the order from your{" "}
          <Link href="/orders" className="font-medium text-brand-700 hover:underline">
            order history
          </Link>
          . While the order is still awaiting payment or newly placed, there is a
          Cancel order button on that page and cancelling is immediate and free.
        </Prose>
        <Prose>
          Once we have accepted the order we have begun setting it aside, so the
          button goes away. Call{" "}
          <a
            href={`tel:${store.store_phone.replace(/\s/g, "")}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_phone}
          </a>{" "}
          and we will cancel it at no charge as long as it has not left for
          delivery. We cannot cancel an order that is already out for delivery,
          but you can decline it at the door and we will refund it in full.
        </Prose>

        <FactList
          items={[
            {
              label: "Awaiting payment or placed",
              value: "Cancel yourself from the order page. Free, immediate.",
            },
            {
              label: "Accepted or packed",
              value: "Call us. Free cancellation while it is still with us.",
            },
            {
              label: "Out for delivery",
              value: "Decline at the door. Full refund, no delivery charge.",
            },
            {
              label: "Delivered",
              value: "Report a problem the same day. See below.",
            },
          ]}
        />
      </Section>

      <Section title="If we cancel an order" id="we-cancel">
        <Prose>
          Occasionally we have to: a crop does not arrive, stock turns out to be
          below the quality we will sell, or an address turns out to be outside
          our {store.service_radius_km} km delivery area. We call you, explain,
          and refund the whole amount including the delivery charge. If the
          problem is only part of your order, we deliver the rest and refund the
          difference.
        </Prose>
      </Section>

      <Section title="Problems with what arrived" id="problems">
        <Prose>
          Please check your order at the door. Fresh produce and dairy do not keep,
          so we ask you to report problems the same day. Tell the delivery person
          or call{" "}
          <a
            href={`tel:${store.store_phone.replace(/\s/g, "")}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_phone}
          </a>
          , and a photo sent to{" "}
          <a
            href={`mailto:${store.store_email}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_email}
          </a>{" "}
          helps us sort it out quickly.
        </Prose>
        <Prose>We will replace the item on the next delivery or refund it, your choice:</Prose>
        <Bullets
          items={[
            "An item is missing from the bag.",
            "A pack is damaged, leaking or torn.",
            "Produce is spoiled, or dairy is past its date on arrival.",
            "You received something other than what you ordered.",
            "A pack weighs materially less than the size you paid for.",
          ]}
        />
        <Prose>
          What we cannot take back, because we cannot resell it safely: fresh
          produce or dairy returned a day or more later, items stored outside the
          conditions on the pack, and packs opened or part-used where there is
          nothing wrong with the product itself.
        </Prose>
      </Section>

      <Section title="How refunds are paid" id="how-refunds-work">
        <FactList
          items={[
            {
              label: "Paid online (UPI, card, netbanking)",
              value:
                "Refunded to the same method through Razorpay. It reaches your account " +
                "in 5 to 7 working days, depending on your bank.",
            },
            {
              label: "Cash on delivery",
              value:
                "Refunded by UPI or bank transfer to details you give us, usually within " +
                "2 working days of us agreeing the refund.",
            },
            {
              label: "Part refunds",
              value:
                "Where only some items are affected, we refund those items. The delivery " +
                "charge stays unless the whole order is cancelled.",
            },
            {
              label: "Cancelled before delivery",
              value: "The full amount, delivery charge included.",
            },
          ]}
        />
        <Prose>
          We start a refund as soon as we have agreed it with you, and your order
          page shows the refunded amount once it is issued. The time it then takes
          to appear is your bank&apos;s, not ours. If it has not arrived after 7
          working days, call us with your order number and we will chase it with
          Razorpay.
        </Prose>
      </Section>

      <Section title="Failed and unpaid online payments" id="failed-payments">
        <Prose>
          If a payment fails, no order is placed and nothing is charged. Where a
          bank has debited you but the payment did not reach us, it is
          automatically reversed by your bank, normally within 5 to 7 working
          days. Send us the transaction reference and we will confirm what we
          received.
        </Prose>
        <Prose>
          Orders left unpaid at the payment step are released automatically and
          the items go back on sale, so if you are interrupted mid-payment, place
          the order again rather than waiting.
        </Prose>
      </Section>

      <Section title="Minimum order and charges" id="charges">
        <Prose>
          Our minimum order is {formatPaise(store.min_order_paise)} before
          delivery.
          {store.free_delivery_threshold_paise
            ? ` Delivery is free above ${formatPaise(store.free_delivery_threshold_paise)};`
            : ""}{" "}
          otherwise the delivery charge depends on your distance from our store
          and is shown at checkout before you pay. The full table is on our{" "}
          <Link
            href="/delivery-area"
            className="font-medium text-brand-700 hover:underline"
          >
            delivery area page
          </Link>
          . We do not add any other fee, and there is no cancellation charge.
        </Prose>
      </Section>

      <Section title="Getting in touch about a refund" id="contact">
        <Prose>
          Call{" "}
          <a
            href={`tel:${store.store_phone.replace(/\s/g, "")}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_phone}
          </a>{" "}
          or email{" "}
          <a
            href={`mailto:${store.store_email}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_email}
          </a>{" "}
          with your order number. Our{" "}
          <Link href="/contact" className="font-medium text-brand-700 hover:underline">
            contact page
          </Link>{" "}
          has our hours and how to escalate if the first reply does not settle it.
        </Prose>
      </Section>
    </ContentPage>
  );
}
