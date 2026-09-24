import { Mail, MapPin, Phone } from "lucide-react";
import Link from "next/link";

import { env, STORE } from "@/lib/env";
import { getStoreInfo } from "@/lib/store-info";

const SHOP_LINKS = [
  { href: "/products", label: "All products" },
  { href: "/products?category=mushrooms", label: "Mushrooms" },
  { href: "/products?category=corn", label: "Corn" },
  { href: "/products?category=milk-dairy", label: "Milk & dairy" },
  { href: "/products?category=ghee-butter", label: "Ghee & butter" },
];

const HELP_LINKS = [
  { href: "/orders", label: "Track an order" },
  { href: "/delivery-area", label: "Delivery area" },
  { href: "/contact", label: "Contact us" },
  { href: "/refund-policy", label: "Cancellations & refunds" },
];

const LEGAL_LINKS = [
  { href: "/about", label: "About us" },
  { href: "/terms", label: "Terms of service" },
  { href: "/privacy", label: "Privacy policy" },
];

export async function SiteFooter() {
  // Cached for five minutes, so this costs nothing per page render.
  const store = await getStoreInfo();

  return (
    <footer className="mt-16 border-t border-gray-200 bg-white">
      <div className="container-page grid gap-8 py-12 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <div className="flex items-center gap-2">
            <span
              className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-lg font-bold text-white"
              aria-hidden="true"
            >
              A
            </span>
            <span className="text-lg font-semibold text-gray-900">{STORE.name}</span>
          </div>
          <p className="mt-3 text-sm text-gray-600">{STORE.tagline}</p>
          <p className="mt-4 flex items-start gap-2 text-sm text-gray-600">
            <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
            We deliver within {STORE.radiusKm} km of {STORE.city}, Andhra Pradesh.
          </p>
        </div>

        <FooterColumn title="Shop" links={SHOP_LINKS} />
        <FooterColumn title="Help" links={HELP_LINKS} />

        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-900">
            Get in touch
          </h2>
          <ul className="mt-4 space-y-3 text-sm">
            <li>
              <a
                href={`tel:${env.storePhone.replace(/\s/g, "")}`}
                className="flex items-center gap-2 text-gray-600 hover:text-brand-700"
              >
                <Phone className="h-4 w-4 text-brand-600" aria-hidden="true" />
                {env.storePhone}
              </a>
            </li>
            <li>
              <a
                href={`mailto:${env.storeEmail}`}
                className="flex items-center gap-2 text-gray-600 hover:text-brand-700"
              >
                <Mail className="h-4 w-4 text-brand-600" aria-hidden="true" />
                {env.storeEmail}
              </a>
            </li>
          </ul>

          <ul className="mt-6 space-y-2 text-sm">
            {LEGAL_LINKS.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="text-gray-600 hover:text-brand-700">
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="border-t border-gray-100">
        <div className="container-page flex flex-col gap-2 py-6 text-xs text-gray-500 sm:flex-row sm:items-center sm:justify-between">
          <p>
            &copy; {new Date().getFullYear()} {STORE.name}. All rights reserved.
          </p>
          {/* Never advertise a payment method the shop does not currently take. */}
          <p>
            {store.online_payment_enabled
              ? "Pay online with UPI, cards and netbanking, or choose cash on delivery."
              : "Pay cash on delivery when your order arrives."}
          </p>
        </div>
      </div>
    </footer>
  );
}

function FooterColumn({
  title,
  links,
}: {
  title: string;
  links: { href: string; label: string }[];
}) {
  return (
    <div>
      <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-900">{title}</h2>
      <ul className="mt-4 space-y-2 text-sm">
        {links.map((link) => (
          <li key={link.href}>
            <Link href={link.href} className="text-gray-600 hover:text-brand-700">
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
