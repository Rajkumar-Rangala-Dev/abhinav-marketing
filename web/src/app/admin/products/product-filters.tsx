"use client";

import { useRouter, useSearchParams } from "next/navigation";

import type { CategoryAdmin } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export function ProductFilters({ categories }: { categories: CategoryAdmin[] }) {
  const router = useRouter();
  const searchParams = useSearchParams();

  function update(key: string, value: string | null) {
    const params = new URLSearchParams(searchParams.toString());
    if (value === null || value === "") {
      params.delete(key);
    } else {
      params.set(key, value);
    }
    params.delete("page");
    const query = params.toString();
    router.push(query ? `/admin/products?${query}` : "/admin/products");
  }

  const lowStockOnly = searchParams.get("low_stock") === "1";
  const activeFilter = searchParams.get("is_active");

  return (
    <div className="flex flex-wrap items-end gap-3">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const value = new FormData(event.currentTarget).get("q");
          update("q", value ? String(value) : null);
        }}
        role="search"
        className="w-full sm:w-72"
      >
        <label htmlFor="product-search" className="sr-only">
          Search products
        </label>
        <input
          id="product-search"
          name="q"
          type="search"
          defaultValue={searchParams.get("q") ?? ""}
          placeholder="Name or SKU"
          className="h-10 w-full rounded-lg border border-gray-300 px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
        />
      </form>

      <div>
        <label htmlFor="category-filter" className="sr-only">
          Category
        </label>
        <select
          id="category-filter"
          value={searchParams.get("category_id") ?? ""}
          onChange={(event) => update("category_id", event.target.value || null)}
          className="h-10 rounded-lg border border-gray-300 bg-white px-3 text-sm focus:border-brand-500 focus:outline-none"
        >
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name} ({category.product_count})
            </option>
          ))}
        </select>
      </div>

      <button
        type="button"
        onClick={() => update("low_stock", lowStockOnly ? null : "1")}
        aria-pressed={lowStockOnly}
        className={cn(
          "h-10 rounded-lg border px-3 text-sm font-medium",
          lowStockOnly
            ? "border-accent-300 bg-accent-50 text-accent-800"
            : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50",
        )}
      >
        Running low
      </button>

      <button
        type="button"
        onClick={() => update("is_active", activeFilter === "false" ? null : "false")}
        aria-pressed={activeFilter === "false"}
        className={cn(
          "h-10 rounded-lg border px-3 text-sm font-medium",
          activeFilter === "false"
            ? "border-gray-400 bg-gray-100 text-gray-900"
            : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50",
        )}
      >
        Unlisted only
      </button>
    </div>
  );
}
