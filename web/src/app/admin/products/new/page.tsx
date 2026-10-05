import { ChevronLeft } from "lucide-react";
import Link from "next/link";

import { ProductForm } from "@/components/admin/product-form";
import { Alert } from "@/components/ui/alert";
import { serverFetch } from "@/lib/api/server";
import type { CategoryAdmin } from "@/lib/api/types";

export const metadata = { title: "Add product" };

export default async function NewProductPage() {
  const categories = await serverFetch<CategoryAdmin[]>("/admin/categories");
  const active = categories.filter((category) => category.is_active);

  return (
    <div className="space-y-6">
      <Link
        href="/admin/products"
        className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        Back to products
      </Link>

      <div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">Add a product</h1>
        <p className="mt-1 text-sm text-gray-600">
          Give it a name, a category and at least one pack size with a price.
        </p>
      </div>

      {active.length === 0 ? (
        <Alert tone="warning" title="No categories yet">
          A product has to belong to a category.{" "}
          <Link href="/admin/categories/new" className="font-medium underline">
            Add a category
          </Link>{" "}
          first, then come back here.
        </Alert>
      ) : (
        <ProductForm categories={active} />
      )}
    </div>
  );
}
