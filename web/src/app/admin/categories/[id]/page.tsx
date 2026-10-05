import { ChevronLeft, Package, Plus } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CategoryForm } from "@/components/admin/category-form";
import { buttonStyles } from "@/components/ui/button";
import { serverFetch } from "@/lib/api/server";
import type { CategoryAdmin } from "@/lib/api/types";

interface PageProps {
  params: Promise<{ id: string }>;
}

/**
 * There is no GET /admin/categories/{id}, so the one category is picked out of
 * the list. The list is short by nature — a grocery shop has a handful of
 * categories — so this costs nothing and avoids adding an endpoint.
 */
async function findCategory(id: string): Promise<CategoryAdmin | null> {
  const categories = await serverFetch<CategoryAdmin[]>("/admin/categories");
  return categories.find((category) => String(category.id) === id) ?? null;
}

export async function generateMetadata({ params }: PageProps) {
  const { id } = await params;
  const category = await findCategory(id);
  return { title: category?.name ?? "Category" };
}

export default async function EditCategoryPage({ params }: PageProps) {
  const { id } = await params;
  const category = await findCategory(id);
  if (!category) notFound();

  return (
    <div className="space-y-6">
      <Link
        href="/admin/categories"
        className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        Back to categories
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">{category.name}</h1>
          <p className="mt-1 text-sm text-gray-600">
            {category.product_count} product{category.product_count === 1 ? "" : "s"} in this
            category.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Link
            href={`/admin/products?category_id=${category.id}`}
            className={buttonStyles({ variant: "outline", size: "sm" })}
          >
            <Package className="h-4 w-4" aria-hidden="true" />
            View products
          </Link>
          <Link
            href="/admin/products/new"
            className={buttonStyles({ variant: "outline", size: "sm" })}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add product
          </Link>
        </div>
      </div>

      <CategoryForm category={category} />
    </div>
  );
}
