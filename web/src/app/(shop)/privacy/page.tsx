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

export const metadata: Metadata = {
  title: "Privacy policy",
  description:
    `What personal information ${STORE.name} collects, why we need it, who we ` +
    "share it with, and the rights you have over it.",
};

const LAST_UPDATED = "15 September 2026";

export default async function PrivacyPage() {
  const store = await getStoreInfo();
  const mailto = `mailto:${store.store_email}`;

  return (
    <ContentPage
      title="Privacy policy"
      updatedAt={LAST_UPDATED}
      intro={
        <>
          We collect the least we can get away with: enough to deliver your order
          and talk to you about it. We do not sell your data, and we do not use it
          for advertising.
        </>
      }
    >
      <Section title="Who is responsible" id="controller">
        <Prose>
          {store.store_name}, {store.store_address}, decides how the personal
          information described here is used. For anything about your data, write
          to{" "}
          <a href={mailto} className="font-medium text-brand-700 hover:underline">
            {store.store_email}
          </a>{" "}
          or call{" "}
          <a
            href={`tel:${store.store_phone.replace(/\s/g, "")}`}
            className="font-medium text-brand-700 hover:underline"
          >
            {store.store_phone}
          </a>
          .
        </Prose>
      </Section>

      <Section title="What we collect and why" id="what-we-collect">
        <FactList
          items={[
            {
              label: "Name and phone number",
              value:
                "To identify your order and so our delivery person can call you when they arrive.",
            },
            {
              label: "Email address",
              value:
                "To send order confirmations and delivery updates, and to reset your password.",
            },
            {
              label: "Delivery addresses",
              value:
                "To deliver to you, and to check the address is inside our " +
                `${store.service_radius_km} km service area. We keep the approximate ` +
                "coordinates and distance so we can price delivery.",
            },
            {
              label: "Order history",
              value:
                "To show you past orders, handle refunds, and meet our tax and accounting obligations.",
            },
            {
              label: "Payment records",
              value:
                "The amount, method, status and Razorpay reference. We never receive or " +
                "store your card number, UPI PIN or netbanking credentials.",
            },
            {
              label: "Account credentials",
              value:
                "Your password is stored only as a cryptographic hash (Argon2). We cannot read it.",
            },
            {
              label: "Technical logs",
              value:
                "IP address, browser type and timestamps, kept briefly to spot abuse, " +
                "diagnose faults and rate-limit sign-in attempts.",
            },
          ]}
        />
        <Prose>
          We do not collect more than this. We do not ask for your date of birth,
          gender, government ID or bank details, and we do not track your location
          in the background.
        </Prose>
      </Section>

      <Section title="Our legal basis" id="legal-basis">
        <Bullets
          items={[
            "To perform our contract with you: everything needed to take, deliver and refund an order.",
            "To meet legal obligations: keeping invoices and tax records for the period Indian law requires.",
            "Our legitimate interests: keeping the site secure, preventing fraud and abuse, and fixing faults.",
            "Your consent: only for optional things, such as marketing email, which you can withdraw at any time.",
          ]}
        />
      </Section>

      <Section title="Who we share it with" id="sharing">
        <Prose>
          Only the services we need to run the shop, and only what each one needs:
        </Prose>
        <FactList
          items={[
            {
              label: "Razorpay",
              value:
                "Our payment gateway. Receives your order amount, order reference and " +
                "contact details to process the payment and any refund. Card and UPI " +
                "credentials go to them directly, never through us.",
            },
            {
              label: "Google Maps Platform",
              value:
                "Converts a delivery address into coordinates so we can measure the " +
                "distance from our store.",
            },
            {
              label: "Cloudinary",
              value: "Hosts our product photographs. It holds no customer data.",
            },
            {
              label: "Our email provider",
              value:
                "Sends order confirmations, delivery updates and password resets to " +
                "your email address.",
            },
            {
              label: "Our hosting provider",
              value: "Runs the website and database on our behalf, inside India where available.",
            },
            {
              label: "Our delivery staff",
              value:
                "See only your name, phone number, delivery address and what is in the " +
                "order, for the delivery they are making.",
            },
          ]}
        />
        <Callout title="We do not sell your data">
          <p>
            We do not sell, rent or trade your personal information, and we do not
            share it with advertising networks or data brokers. We will disclose it
            if a court or a law enforcement authority lawfully requires us to.
          </p>
        </Callout>
      </Section>

      <Section title="Cookies" id="cookies">
        <Prose>
          We use a small number of strictly necessary cookies and nothing else. We
          run no advertising or analytics trackers, so there is no consent banner
          to dismiss.
        </Prose>
        <Bullets
          items={[
            "Session cookies that keep you signed in. They are httpOnly, so scripts on the page cannot read them.",
            "A cookie holding your cart while you are signed out, so it survives a page reload.",
            "A cookie protecting forms against cross-site request forgery.",
          ]}
        />
        <Prose>
          Blocking these will stop you from signing in or checking out. Clearing
          them signs you out.
        </Prose>
      </Section>

      <Section title="How long we keep it" id="retention">
        <FactList
          items={[
            {
              label: "Your account",
              value: "Until you ask us to delete it.",
            },
            {
              label: "Orders and invoices",
              value:
                "Eight years from the end of the financial year, as Indian tax law requires. " +
                "This is why we cannot erase an order you have already received.",
            },
            {
              label: "Saved addresses",
              value: "Until you delete them, or until we close your account.",
            },
            {
              label: "Technical logs",
              value: "Up to 90 days.",
            },
            {
              label: "Password reset links",
              value: "They expire within an hour and are single-use.",
            },
          ]}
        />
      </Section>

      <Section title="How we protect it" id="security">
        <Bullets
          items={[
            "Traffic between your browser and us is encrypted with HTTPS.",
            "Passwords are stored as Argon2 hashes, never as text we could read.",
            "Sign-in sessions use short-lived tokens that rotate, so a stolen token has a narrow window.",
            "Sign-in and checkout are rate-limited to slow down automated attacks.",
            "Only the shop owner's admin account can see customer orders, and admin actions are recorded in an audit log.",
          ]}
        />
        <Prose>
          No system is perfectly secure. If a breach ever affects your data, we
          will tell you and the relevant authority promptly. If you spot a
          security problem, please report it to{" "}
          <a href={mailto} className="font-medium text-brand-700 hover:underline">
            {store.store_email}
          </a>{" "}
          rather than posting it publicly.
        </Prose>
      </Section>

      <Section title="Your rights" id="your-rights">
        <Prose>
          Under India&apos;s Digital Personal Data Protection Act, 2023, you can
          ask us to:
        </Prose>
        <Bullets
          items={[
            "Tell you what personal data we hold about you and who we have shared it with.",
            "Correct anything inaccurate or incomplete. You can edit your name, phone number and addresses yourself in account settings.",
            "Erase your data, except records we must keep for tax purposes.",
            "Withdraw consent for anything optional, such as marketing email.",
            "Nominate someone to exercise these rights if you die or become incapacitated.",
          ]}
        />
        <Prose>
          Email{" "}
          <a href={mailto} className="font-medium text-brand-700 hover:underline">
            {store.store_email}
          </a>{" "}
          from your registered address and we will respond within 30 days. There
          is no charge. If you are not satisfied with our answer you may complain
          to the Data Protection Board of India.
        </Prose>
      </Section>

      <Section title="Children" id="children">
        <Prose>
          This shop is for adults. We do not knowingly collect data about anyone
          under 18. If you believe a child has created an account, tell us and we
          will delete it.
        </Prose>
      </Section>

      <Section title="Marketing" id="marketing">
        <Prose>
          Transactional email about an order you placed is not marketing, and we
          send it because you ordered. We will only send offers or newsletters if
          you have opted in, and every one carries an unsubscribe link.
        </Prose>
      </Section>

      <Section title="Changes to this policy" id="changes">
        <Prose>
          If we change how we use your data we will update this page and its date.
          For anything significant we will email you before it takes effect.
        </Prose>
      </Section>

      <Section title="Contact us" id="contact">
        <Prose>
          Questions about this policy, or a request about your data:{" "}
          <a href={mailto} className="font-medium text-brand-700 hover:underline">
            {store.store_email}
          </a>
          . Our{" "}
          <Link href="/contact" className="font-medium text-brand-700 hover:underline">
            contact page
          </Link>{" "}
          has our phone number, address and hours.
        </Prose>
      </Section>
    </ContentPage>
  );
}
