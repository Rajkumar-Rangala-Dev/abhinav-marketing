import { ChevronRight, Leaf, MapPin, ShieldCheck, Truck } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Reveal } from "@/components/motion/reveal";
import { ProductGallery } from "@/components/shop/product-gallery";
import { ProductGrid } from "@/components/shop/product-grid";
import { VariantPicker } from "@/components/shop/variant-picker";
import { Badge } from "@/components/ui/badge";
import { getProduct, getProducts } from "@/lib/api/catalog";
import { env, STORE } from "@/lib/env";
import { formatPaise } from "@/lib/utils";

export const revalidate = 60;

interface PageProps {
  params: Promise<{ slug: string }>;
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const product = await getProduct(slug).catch(() => null);

  if (!product) {
    return { title: "Product not found", robots: { index: false, follow: false } };
  }

  const description =
    product.short_description ??
    `Order ${product.name} online in ${STORE.city}. Fresh stock, delivered to your door.`;

  return {
    title: product.name,
    description,
    alternates: { canonical: `/products/${product.slug}` },
    openGraph: {
      title: `${product.name} | ${STORE.name}`,
      description,
      type: "website",
      images: product.image_url ? [{ url: product.image_url }] : undefined,
    },
  };
}

export default async function ProductPage({ params }: PageProps) {
  const { slug } = await params;
  const product = await getProduct(slug);

  if (!product) notFound();

  const related = await getProducts({
    category: product.category.slug,
    pageSize: 5,
    inStockOnly: true,
  })
    .then((response) => response.items.filter((item) => item.id !== product.id).slice(0, 4))
    .catch(() => []);

  return (
    <div className="container-page py-6">
      <nav aria-label="Breadcrumb" className="mb-5">
        <ol className="flex flex-wrap items-center gap-1 text-sm text-gray-500">
          <li>
            <Link href="/" className="hover:text-brand-700">
              Home
            </Link>
          </li>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
          <li>
            <Link href="/products" className="hover:text-brand-700">
              Products
            </Link>
          </li>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
          <li>
            <Link
              href={`/products?category=${product.category.slug}`}
              className="hover:text-brand-700"
            >
              {product.category.name}
            </Link>
          </li>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
          <li aria-current="page" className="font-medium text-gray-900">
            {product.name}
          </li>
        </ol>
      </nav>

      <div className="grid gap-8 lg:grid-cols-2">
        <ProductGallery product={product} />

        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Link href={`/products?category=${product.category.slug}`}>
              <Badge tone="brand">{product.category.name}</Badge>
            </Link>
            {product.is_featured && <Badge tone="accent">Popular</Badge>}
          </div>

          <h1 className="mt-3 text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">
            {product.name}
          </h1>

          {product.short_description && (
            <p className="mt-2 text-base text-gray-600">{product.short_description}</p>
          )}

          {product.origin && (
            <p className="mt-3 flex items-center gap-1.5 text-sm text-gray-500">
              <MapPin className="h-4 w-4 text-brand-600" aria-hidden="true" />
              {product.origin}
            </p>
          )}

          <div className="mt-6">
            <VariantPicker product={product} />
          </div>

          <ul className="mt-6 grid gap-3 sm:grid-cols-2">
            <Assurance icon={Truck} text={`Delivered across ${STORE.city}`} />
            <Assurance icon={Leaf} text="Packed the day it is delivered" />
            <Assurance icon={ShieldCheck} text="Cash on delivery available" />
            <Assurance
              icon={Truck}
              text={`Free delivery above ${formatPaise(80000)}`}
            />
          </ul>
        </div>
      </div>

      {(product.description || product.brand) && (
        <Reveal as="section" className="mt-12 max-w-3xl">
          <h2 className="text-lg font-semibold text-gray-900">About this product</h2>
          {product.description && (
            <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-gray-700">
              {product.description}
            </p>
          )}
          <dl className="mt-6 grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
            {product.brand && (
              <div className="flex gap-2">
                <dt className="text-gray-500">Brand</dt>
                <dd className="font-medium text-gray-900">{product.brand}</dd>
              </div>
            )}
            <div className="flex gap-2">
              <dt className="text-gray-500">Pack sizes</dt>
              <dd className="font-medium text-gray-900">
                {product.variants.map((variant) => variant.label).join(", ")}
              </dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-gray-500">Questions</dt>
              <dd className="font-medium text-gray-900">
                <a href={`tel:${env.storePhone.replace(/\s/g, "")}`} className="hover:underline">
                  {env.storePhone}
                </a>
              </dd>
            </div>
          </dl>
        </Reveal>
      )}

      {related.length > 0 && (
        <section className="mt-14">
          <h2 className="mb-5 text-xl font-bold tracking-tight text-gray-900">
            More from {product.category.name}
          </h2>
          <ProductGrid products={related} />
        </section>
      )}
    </div>
  );
}

function Assurance({
  icon: Icon,
  text,
}: {
  icon: typeof Truck;
  text: string;
}) {
  return (
    <li className="flex items-center gap-2 text-sm text-gray-600">
      <Icon className="h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
      {text}
    </li>
  );
}
