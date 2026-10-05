import { ChevronLeft } from "lucide-react";
import Link from "next/link";

import { CategoryForm } from "@/components/admin/category-form";

export const metadata = { title: "Add category" };

export default function NewCategoryPage() {
  return (
    <div className="space-y-6">
      <Link
        href="/admin/categories"
        className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        Back to categories
      </Link>

      <div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">Add a category</h1>
        <p className="mt-1 text-sm text-gray-600">
          Categories group your products in the shop. Add one, then add products to it.
        </p>
      </div>

      <CategoryForm />
    </div>
  );
}
