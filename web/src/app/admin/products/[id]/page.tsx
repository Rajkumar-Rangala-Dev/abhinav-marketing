import { ChevronLeft, Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ProductForm } from "@/components/admin/product-form";
import { ProductVisibilityToggle } from "@/components/admin/product-visibility-toggle";
import { buttonStyles } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";
import { serverFetch } from "@/lib/api/server";
import type { CategoryAdmin, ProductAdmin } from "@/lib/api/types";

interface PageProps {
  params: Promise<{ id: string }>;
}

export async function generateMetadata({ params }: PageProps) {
  const { id } = await params;
  try {
    const product = await serverFetch<ProductAdmin>(`/admin/products/${id}`);
    return { title: product.name };
  } catch {
    return { title: "Product" };
  }
}

export default async function EditProductPage({ params }: PageProps) {
  const { id } = await params;

  let product: ProductAdmin;
  try {
    product = await serverFetch<ProductAdmin>(`/admin/products/${id}`);
  } catch (error) {
    if (error instanceof ApiError && error.isNotFound) notFound();
    throw error;
  }

  const categories = await serverFetch<CategoryAdmin[]>("/admin/categories");

  return (
    <div className="space-y-6">
      <Link
        href="/admin/products"
        className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        Back to products
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">{product.name}</h1>
          <p className="mt-1 text-sm text-gray-600">
            {product.category_name} &middot; {product.variants.length} pack size
            {product.variants.length === 1 ? "" : "s"} &middot; {product.total_stock} in stock
          </p>
        </div>

        <div className="flex items-center gap-3">
          {product.is_active && (
            <Link
              href={`/products/${product.slug}`}
              target="_blank"
              className={buttonStyles({ variant: "outline", size: "sm" })}
            >
              <Eye className="h-4 w-4" aria-hidden="true" />
              View in shop
            </Link>
          )}
          <ProductVisibilityToggle productId={product.id} isActive={product.is_active} />
        </div>
      </div>

      {!product.is_active && (
        <p className="flex items-center gap-2 rounded-lg border border-gray-300 bg-gray-100 px-4 py-3 text-sm text-gray-700">
          <EyeOff className="h-4 w-4 shrink-0" aria-hidden="true" />
          This product is unlisted. Customers cannot see or order it, and it still appears on
          past orders.
        </p>
      )}

      {/*
        Hidden categories are dropped from the picker, except the one this
        product is already in. Without that exception, editing a product whose
        category has since been hidden would show a picker that does not contain
        its own category, so the select would fall back to the first option and
        saving would silently move the product elsewhere.
      */}
      <ProductForm
        categories={categories.filter(
          (c) => c.is_active || c.id === product.category_id,
        )}
        product={product}
      />
    </div>
  );
}
