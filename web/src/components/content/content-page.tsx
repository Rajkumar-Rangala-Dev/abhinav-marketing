/**
 * Layout primitives for the storefront's content pages: about, contact, terms,
 * privacy, delivery area and the refund policy.
 *
 * These pages are mostly prose. The project does not use the Tailwind
 * typography plugin, so the spacing and type scale live here once instead of
 * being re-typed in six files.
 */

import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function ContentPage({
  title,
  intro,
  updatedAt,
  children,
}: {
  title: string;
  intro?: ReactNode;
  /** Shown as "Last updated ..." on policy pages. */
  updatedAt?: string;
  children: ReactNode;
}) {
  return (
    <div className="container-page py-10">
      <div className="mx-auto max-w-3xl">
        <header>
          <h1 className="text-3xl font-bold tracking-tight text-gray-900 sm:text-4xl">
            {title}
          </h1>
          {intro ? <div className="mt-4 text-lg text-gray-600">{intro}</div> : null}
          {updatedAt ? (
            <p className="mt-4 text-sm text-gray-500">Last updated {updatedAt}</p>
          ) : null}
        </header>

        <div className="mt-10 space-y-10">{children}</div>
      </div>
    </div>
  );
}

export function Section({
  title,
  id,
  children,
}: {
  title: string;
  id?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-24">
      <h2 className="text-xl font-semibold tracking-tight text-gray-900">{title}</h2>
      <div className="mt-3 space-y-3 text-gray-700">{children}</div>
    </section>
  );
}

export function Prose({ children }: { children: ReactNode }) {
  return <p className="leading-relaxed">{children}</p>;
}

export function Bullets({
  items,
  className,
}: {
  items: ReactNode[];
  className?: string;
}) {
  return (
    <ul className={cn("list-disc space-y-2 pl-5 leading-relaxed", className)}>
      {items.map((item, index) => (
        // Policy copy is static and ordered, so the index is a stable key.
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}

/** A callout for the one thing on the page a customer must not miss. */
export function Callout({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
      {title ? <p className="font-semibold">{title}</p> : null}
      <div className={cn("space-y-2 leading-relaxed", title && "mt-1")}>{children}</div>
    </div>
  );
}

/** Label/value rows, used for contact details and delivery facts. */
export function FactList({
  items,
}: {
  items: { label: string; value: ReactNode }[];
}) {
  return (
    <dl className="divide-y divide-gray-100 rounded-xl border border-gray-200 bg-white">
      {items.map((item) => (
        <div key={item.label} className="grid gap-1 p-4 sm:grid-cols-3 sm:gap-4">
          <dt className="text-sm font-medium text-gray-500">{item.label}</dt>
          <dd className="text-sm text-gray-900 sm:col-span-2">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
