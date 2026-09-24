import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";

import { env, STORE } from "@/lib/env";

import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(env.siteUrl),
  title: {
    default: `${STORE.name} | ${STORE.tagline}`,
    template: `%s | ${STORE.name}`,
  },
  description:
    "Order farm-fresh mushrooms, sweet corn, milk, curd, paneer and ghee online in " +
    "Visakhapatnam. Same-quality produce delivered within 20 km, pay online or cash on delivery.",
  keywords: [
    "mushrooms Visakhapatnam",
    "fresh milk delivery Vizag",
    "paneer home delivery Visakhapatnam",
    "sweet corn Vizag",
    "grocery delivery Visakhapatnam",
  ],
  openGraph: {
    type: "website",
    locale: "en_IN",
    siteName: STORE.name,
    title: `${STORE.name} | ${STORE.tagline}`,
    description:
      "Farm-fresh mushrooms, corn and dairy delivered across Visakhapatnam within 20 km.",
  },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: "#16a34a",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={inter.variable}>
      <body>{children}</body>
    </html>
  );
}
