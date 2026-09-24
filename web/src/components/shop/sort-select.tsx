"use client";

import { useRouter, useSearchParams } from "next/navigation";

import { SORT_OPTIONS, type ProductSort } from "@/lib/api/types";

export function SortSelect({ value }: { value: ProductSort }) {
  const router = useRouter();
  const searchParams = useSearchParams();

  function onChange(event: React.ChangeEvent<HTMLSelectElement>) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("sort", event.target.value);
    params.delete("page"); // a new order means page 1
    router.push(`/products?${params.toString()}`);
  }

  return (
    <div className="flex items-center gap-2">
      <label htmlFor="sort" className="whitespace-nowrap text-sm text-gray-600">
        Sort by
      </label>
      <select
        id="sort"
        value={value}
        onChange={onChange}
        className="h-10 rounded-lg border border-gray-300 bg-white px-3 text-sm text-gray-900
          focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
      >
        {SORT_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
