import { PackageSearch } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { CategoryNav } from "@/components/shop/category-nav";
import { Pagination } from "@/components/shop/pagination";
import { ProductGrid } from "@/components/shop/product-grid";
import { SortSelect } from "@/components/shop/sort-select";
import { EmptyState } from "@/components/ui/empty-state";
import { ProductGridSkeleton } from "@/components/ui/skeleton";
import { getCategories, getProducts } from "@/lib/api/catalog";
import type { PageMeta, ProductSort } from "@/lib/api/types";
import { SORT_OPTIONS } from "@/lib/api/types";

export const revalidate = 60;

const PAGE_SIZE = 24;

type SearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function parseSort(value: string | undefined): ProductSort {
  const match = SORT_OPTIONS.find((option) => option.value === value);
  return match ? match.value : "relevance";
}

export async function generateMetadata({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}): Promise<Metadata> {
  const params = await searchParams;
  const q = first(params.q);
  const category = first(params.category);

  if (q) {
    return {
      title: `Search: ${q}`,
      description: `Products matching "${q}" available for delivery in Visakhapatnam.`,
      robots: { index: false, follow: true },
    };
  }
  if (category) {
    const name = category.replace(/-/g, " ");
    return {
      title: `${name} online in Visakhapatnam`,
      description: `Order fresh ${name} online with same-day packing and next-day delivery across Visakhapatnam.`,
    };
  }
  return {
    title: "All products",
    description:
      "Browse every mushroom, corn and dairy product we stock, with prices and pack sizes.",
  };
}

export default async function ProductsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const q = first(params.q);
  const category = first(params.category);
  const sort = parseSort(first(params.sort));
  const page = Math.max(1, Number(first(params.page) ?? 1) || 1);
  const inStockOnly = first(params.in_stock) === "1";

  const categories = await getCategories().catch(() => []);

  return (
    <div className="container-page py-8">
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">
          {q ? `Results for "${q}"` : category ? categoryTitle(category, categories) : "All products"}
        </h1>
        <p className="mt-1 text-sm text-gray-600">
          Prices include everything. Delivery is calculated at checkout based on your distance
          from our store.
        </p>
      </header>

      <div className="space-y-4">
        <CategoryNav categories={categories} activeSlug={category} query={q} />

        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 pb-4">
          <Suspense fallback={<div className="h-10 w-48 rounded-lg bg-gray-100" />}>
            <SortSelect value={sort} />
          </Suspense>
        </div>
      </div>

      <div className="mt-6">
        <Suspense key={`${q}-${category}-${sort}-${page}`} fallback={<ProductGridSkeleton />}>
          <Results
            q={q}
            category={category}
            sort={sort}
            page={page}
            inStockOnly={inStockOnly}
            searchParams={params}
          />
        </Suspense>
      </div>
    </div>
  );
}

function categoryTitle(slug: string, categories: { slug: string; name: string }[]): string {
  return categories.find((category) => category.slug === slug)?.name ?? "Products";
}

async function Results({
  q,
  category,
  sort,
  page,
  inStockOnly,
  searchParams,
}: {
  q?: string;
  category?: string;
  sort: ProductSort;
  page: number;
  inStockOnly: boolean;
  searchParams: SearchParams;
}) {
  let response;
  try {
    response = await getProducts({
      q,
      category,
      sort,
      page,
      pageSize: PAGE_SIZE,
      inStockOnly,
    });
  } catch {
    return (
      <EmptyState
        title="We could not load products"
        description="Something went wrong reaching the store. Please try again in a moment."
        action={{ label: "Reload", href: "/products" }}
      />
    );
  }

  const { items } = response;
  const meta = response.meta as unknown as PageMeta;

  if (items.length === 0) {
    return (
      <EmptyState
        icon={<PackageSearch className="h-10 w-10" />}
        title={q ? `No products match "${q}"` : "Nothing here yet"}
        description={
          q
            ? "Try a shorter word, or browse the categories above."
            : "This category has nothing in stock right now. Please check back tomorrow."
        }
        action={{ label: "Browse all products", href: "/products" }}
      />
    );
  }

  const flatParams: Record<string, string | undefined> = {};
  for (const [key, value] of Object.entries(searchParams)) {
    flatParams[key] = first(value);
  }

  return (
    <div className="space-y-8">
      <p className="text-sm text-gray-600" role="status">
        Showing {items.length} of {meta.total_items}{" "}
        {meta.total_items === 1 ? "product" : "products"}
      </p>

      <ProductGrid products={items} />

      <Pagination meta={meta} searchParams={flatParams} />
    </div>
  );
}
