import { AlertTriangle, Plus } from "lucide-react";
import Link from "next/link";

import { StockEditor } from "@/components/admin/stock-editor";
import { ProductImage } from "@/components/shop/product-image";
import { Badge } from "@/components/ui/badge";
import { buttonStyles } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Pagination } from "@/components/shop/pagination";
import { serverFetch } from "@/lib/api/server";
import type { CategoryAdmin, Page, PageMeta, ProductAdmin } from "@/lib/api/types";
import { cn, formatPaise } from "@/lib/utils";

import { ProductFilters } from "./product-filters";

export const metadata = { title: "Products" };

type SearchParams = Record<string, string | undefined>;

export default async function AdminProductsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const page = Math.max(1, Number(params.page ?? 1) || 1);

  const [products, categories] = await Promise.all([
    serverFetch<Page<ProductAdmin>>("/admin/products", {
      query: {
        page,
        page_size: 25,
        q: params.q,
        category_id: params.category_id,
        is_active: params.is_active,
        low_stock_only: params.low_stock === "1" ? true : undefined,
      },
    }),
    serverFetch<CategoryAdmin[]>("/admin/categories"),
  ]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">Products</h1>
          <p className="mt-1 text-sm text-gray-600">
            {products.meta.total_items} product{products.meta.total_items === 1 ? "" : "s"}.
            Edit prices and stock here, or open one to change its details.
          </p>
        </div>
        <Link href="/admin/products/new" className={buttonStyles({})}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add product
        </Link>
      </div>

      <ProductFilters categories={categories} />

      {products.items.length === 0 ? (
        <EmptyState
          title="No products match"
          description="Try a different search, or add your first product."
          action={{ label: "Add product", href: "/admin/products/new" }}
        />
      ) : (
        <>
          <ul className="space-y-3">
            {products.items.map((product) => (
              <li
                key={product.id}
                className={cn(
                  "rounded-xl border bg-white p-4",
                  product.is_active ? "border-gray-200" : "border-gray-300 bg-gray-50",
                )}
              >
                <div className="flex gap-4">
                  <div className="relative h-16 w-16 shrink-0 overflow-hidden rounded-lg bg-gray-50">
                    <ProductImage src={product.image_url} alt={product.name} sizes="64px" />
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <Link
                          href={`/admin/products/${product.id}`}
                          className="text-sm font-semibold text-gray-900 hover:text-brand-700"
                        >
                          {product.name}
                        </Link>
                        <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-gray-500">
                          <span>{product.category_name}</span>
                          {!product.is_active && <Badge tone="neutral">Unlisted</Badge>}
                          {product.is_featured && <Badge tone="accent">Featured</Badge>}
                          {product.has_low_stock && (
                            <Badge tone="danger">
                              <AlertTriangle className="mr-1 h-3 w-3" aria-hidden="true" />
                              Low stock
                            </Badge>
                          )}
                        </p>
                      </div>

                      <p className="whitespace-nowrap text-sm text-gray-600">
                        {product.min_price_paise === product.max_price_paise
                          ? formatPaise(product.min_price_paise)
                          : `${formatPaise(product.min_price_paise)} - ${formatPaise(
                              product.max_price_paise,
                            )}`}
                      </p>
                    </div>

                    <div className="mt-3 space-y-2">
                      {product.variants.map((variant) => (
                        <StockEditor
                          key={variant.id}
                          variant={variant}
                          productName={product.name}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              </li>
            ))}
          </ul>

          <Pagination
            meta={products.meta as PageMeta}
            searchParams={params}
            basePath="/admin/products"
          />
        </>
      )}
    </div>
  );
}
