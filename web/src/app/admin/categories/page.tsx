import { Package, Plus, Tags } from "lucide-react";
import Link from "next/link";

import { CategoryVisibilityToggle } from "@/components/admin/category-visibility-toggle";
import { ProductImage } from "@/components/shop/product-image";
import { Badge } from "@/components/ui/badge";
import { buttonStyles } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { serverFetch } from "@/lib/api/server";
import type { CategoryAdmin } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export const metadata = { title: "Categories" };

export default async function AdminCategoriesPage() {
  const categories = await serverFetch<CategoryAdmin[]>("/admin/categories");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">Categories</h1>
          <p className="mt-1 text-sm text-gray-600">
            {categories.length} categor{categories.length === 1 ? "y" : "ies"}. These group
            your products in the shop, in the order shown here.
          </p>
        </div>
        <Link href="/admin/categories/new" className={buttonStyles({})}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add category
        </Link>
      </div>

      {categories.length === 0 ? (
        <EmptyState
          icon={<Tags className="h-10 w-10" />}
          title="No categories yet"
          description="Categories come first: a product has to belong to one. Add a category such as Mushrooms or Dairy, then add products to it."
          action={{ label: "Add category", href: "/admin/categories/new" }}
        />
      ) : (
        <ul className="space-y-3">
          {categories.map((category) => (
            <li
              key={category.id}
              className={cn(
                "rounded-xl border bg-white p-4",
                category.is_active ? "border-gray-200" : "border-gray-300 bg-gray-50",
              )}
            >
              <div className="flex flex-wrap items-center gap-4">
                <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-gray-50">
                  <ProductImage src={category.image_url} alt={category.name} sizes="56px" />
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/admin/categories/${category.id}`}
                      className="text-sm font-semibold text-gray-900 hover:text-brand-700"
                    >
                      {category.name}
                    </Link>
                    {!category.is_active && <Badge tone="neutral">Hidden</Badge>}
                    {category.product_count === 0 && (
                      <Badge tone="info">No products yet</Badge>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-gray-500">
                    Position {category.sort_order} &middot; {category.product_count} product
                    {category.product_count === 1 ? "" : "s"}
                  </p>
                  {category.description && (
                    <p className="mt-1 line-clamp-1 text-xs text-gray-600">
                      {category.description}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/admin/products?category_id=${category.id}`}
                    className={buttonStyles({ variant: "ghost", size: "sm" })}
                  >
                    <Package className="h-4 w-4" aria-hidden="true" />
                    Products
                  </Link>
                  <Link
                    href={`/admin/categories/${category.id}`}
                    className={buttonStyles({ variant: "outline", size: "sm" })}
                  >
                    Edit
                  </Link>
                  <CategoryVisibilityToggle
                    categoryId={category.id}
                    isActive={category.is_active}
                    name={category.name}
                  />
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      <p className="text-xs text-gray-500">
        Hiding a category leaves its products in place. To remove one entirely, move its
        products to another category first &mdash; the shop refuses to delete a category that
        is still in use, so past orders never end up pointing at nothing.
      </p>
    </div>
  );
}
