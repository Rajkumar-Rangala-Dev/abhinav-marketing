import type { Metadata } from "next";
import Link from "next/link";

import { Bullets, ContentPage, Prose, Section } from "@/components/content/content-page";
import { STORE } from "@/lib/env";
import { formatCutoffTime, getStoreInfo } from "@/lib/store-info";
import { formatPaise } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Terms of service",
  description:
    `The terms on which ${STORE.name} sells and delivers groceries in ${STORE.city}.`,
};

const LAST_UPDATED = "15 September 2026";

export default async function TermsPage() {
  const store = await getStoreInfo();
  const cutoff = formatCutoffTime(store.order_cutoff_time);

  return (
    <ContentPage
      title="Terms of service"
      updatedAt={LAST_UPDATED}
      intro={
        <>
          These terms cover your use of this website and any order you place with{" "}
          {store.store_name}. Placing an order means you accept them.
        </>
      }
    >
      <Section title="1. Who we are" id="who-we-are">
        <Prose>
          {store.store_name} is a fresh produce and dairy retail and delivery
          business operating in {STORE.city}, Andhra Pradesh, India, at{" "}
          {store.store_address}. In these terms &ldquo;we&rdquo;, &ldquo;us&rdquo;
          and &ldquo;our&rdquo; mean {store.store_name}; &ldquo;you&rdquo; means
          the person using this website or placing an order.
        </Prose>
        <Prose>
          You can reach us on{" "}
          <a
            href={`tel:${store.store_phone.replace(/\s/g, "")}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_phone}
          </a>{" "}
          or at{" "}
          <a
            href={`mailto:${store.store_email}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_email}
          </a>
          .
        </Prose>
      </Section>

      <Section title="2. Using this website" id="using-the-site">
        <Bullets
          items={[
            "You must be 18 or older to place an order, and able to enter a contract under Indian law.",
            "You need an account to check out, so that we can reach you about the delivery.",
            "Keep your password to yourself. Anything done through your account is treated as done by you. Tell us at once if you think someone else has access.",
            "Give us accurate delivery details. We cannot deliver to an address or phone number that turns out to be wrong.",
            "Do not attempt to disrupt the site, extract data from it in bulk, or use it to place orders you do not intend to accept.",
          ]}
        />
        <Prose>
          We may suspend or close an account that is used for fraud, repeatedly
          refuses delivered orders without cause, or abuses our staff.
        </Prose>
      </Section>

      <Section title="3. Products, prices and availability" id="products">
        <Bullets
          items={[
            "We sell fresh produce, so appearance and weight vary a little between packs. Photographs are indicative.",
            "Prices are in Indian Rupees and include applicable taxes unless stated otherwise on the product page.",
            "Every pack size is priced separately. The price you pay is the one shown for the pack size you add to the cart.",
            "We may change prices at any time, but never after you have placed an order.",
            "Stock counts on the site are live. If an item sells out between your order and packing, we will call you and refund that item.",
            "If a price or description is obviously wrong, we may cancel the affected order and refund you in full rather than honour the error.",
          ]}
        />
      </Section>

      <Section title="4. Orders and when a contract is formed" id="orders">
        <Prose>
          Adding items to the cart and paying is your offer to buy. A contract is
          formed only when we accept the order, which you will see on the order
          page and in a confirmation email. Until then we may decline an order,
          for example because an item is unavailable or the address is outside our{" "}
          {store.service_radius_km} km delivery area. If we decline after you have
          paid, we refund you in full.
        </Prose>
        <Prose>
          The minimum order is {formatPaise(store.min_order_paise)} before
          delivery. Orders placed after {cutoff} are scheduled for the following
          day.
        </Prose>
      </Section>

      <Section title="5. Payment" id="payment">
        <Bullets
          items={[
            <>
              You can pay online by UPI, card or netbanking, or choose cash on
              delivery
              {store.cod_max_order_paise
                ? ` for orders up to ${formatPaise(store.cod_max_order_paise)}`
                : ""}
              .
            </>,
            "Online payments are processed by Razorpay. We never see or store your card number, UPI PIN or netbanking credentials.",
            "An online order is confirmed only once Razorpay confirms the payment to us. If a payment does not complete, the order is released and the items go back on sale.",
            "For cash on delivery, please pay the exact amount shown on the order to our delivery person, who will hand you a receipt.",
            "We may withdraw cash on delivery from an account with a history of refused deliveries.",
          ]}
        />
      </Section>

      <Section title="6. Delivery" id="delivery">
        <Prose>
          We deliver within {store.service_radius_km} km of our {STORE.city}
          store, in the slot you choose at checkout. Delivery charges depend on
          distance and are shown before you pay; the table is on our{" "}
          <Link
            href="/delivery-area"
            className="font-medium text-brand-700 hover:underline"
          >
            delivery area page
          </Link>
          .
        </Prose>
        <Bullets
          items={[
            "Slot times are our target, not a guarantee. Traffic, weather and monsoon conditions can delay a delivery, and we will tell you if that happens.",
            "Someone aged 18 or over must be available at the address during the slot to receive the order.",
            "If nobody is available we try again in the same slot and then call to rearrange. Fresh items that spoil in the meantime cannot be redelivered, and we will discuss a refund with you.",
            "Risk in the goods passes to you on delivery. Ownership passes once we have received payment in full.",
          ]}
        />
      </Section>

      <Section title="7. Cancellations and refunds" id="cancellations">
        <Prose>
          You can cancel free of charge before we accept your order, and by
          calling us at any point before it leaves for delivery. Problems with
          what arrived should be reported the same day. Full detail, including how
          long a refund takes to reach you, is in our{" "}
          <Link
            href="/refund-policy"
            className="font-medium text-brand-700 hover:underline"
          >
            cancellation and refund policy
          </Link>
          , which forms part of these terms.
        </Prose>
      </Section>

      <Section title="8. Food safety and your responsibility" id="food-safety">
        <Prose>
          Store what we deliver as the pack directs, and refrigerate dairy and
          mushrooms promptly. Check labels for allergens and use-by dates before
          eating. We cannot be responsible for food that has been stored or
          handled incorrectly after delivery. Nothing on this site is medical or
          dietary advice.
        </Prose>
      </Section>

      <Section title="9. Our liability" id="liability">
        <Prose>
          We are responsible for supplying goods of the quality described and for
          delivering them to you. Where we are at fault, our liability for any
          order is limited to the value of that order plus its delivery charge.
        </Prose>
        <Prose>
          We are not liable for indirect or consequential losses, such as lost
          profit or the cost of a meal you had to buy elsewhere. Nothing in these
          terms limits liability that cannot be limited under Indian law,
          including under the Consumer Protection Act, 2019, or for death or
          personal injury caused by our negligence.
        </Prose>
      </Section>

      <Section title="10. Things outside our control" id="force-majeure">
        <Prose>
          We are not in breach of these terms if we cannot deliver because of
          something beyond our reasonable control: cyclones and heavy monsoon
          flooding, strikes or bandhs, power or internet failure, government
          restrictions, or a failure at a supplier or payment provider. We will
          tell you as soon as we can and refund any order we cannot fulfil.
        </Prose>
      </Section>

      <Section title="11. Intellectual property" id="ip">
        <Prose>
          The name {store.store_name}, this website, its text, layout and
          photographs are ours. You may use the site to browse and buy. You may
          not copy, republish or use our content commercially without our written
          permission.
        </Prose>
      </Section>

      <Section title="12. Your personal information" id="privacy">
        <Prose>
          We handle your name, phone number, address and order history as set out
          in our{" "}
          <Link href="/privacy" className="font-medium text-brand-700 hover:underline">
            privacy policy
          </Link>
          , which forms part of these terms.
        </Prose>
      </Section>

      <Section title="13. Changes to these terms" id="changes">
        <Prose>
          We may update these terms as the business changes. The version shown
          here, dated at the top of this page, is the one that applies. The terms
          in force when you placed an order are the ones that govern that order.
        </Prose>
      </Section>

      <Section title="14. Governing law and disputes" id="law">
        <Prose>
          These terms are governed by the laws of India. The courts at
          Visakhapatnam, Andhra Pradesh have jurisdiction over any dispute. Before
          going further, please raise it with us: most problems are settled with a
          phone call, and our{" "}
          <Link href="/contact" className="font-medium text-brand-700 hover:underline">
            contact page
          </Link>{" "}
          explains how to escalate.
        </Prose>
      </Section>
    </ContentPage>
  );
}
