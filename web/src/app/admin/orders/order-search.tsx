"use client";

import { Search, X } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

/** Search the queue by order number, customer name, phone, pincode or email. */
export function OrderSearch() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [value, setValue] = useState(searchParams.get("q") ?? "");

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params = new URLSearchParams(searchParams.toString());
    if (value.trim()) {
      params.set("q", value.trim());
    } else {
      params.delete("q");
    }
    params.delete("page");
    router.push(`/admin/orders?${params.toString()}`);
  }

  function clear() {
    setValue("");
    const params = new URLSearchParams(searchParams.toString());
    params.delete("q");
    params.delete("page");
    router.push(`/admin/orders?${params.toString()}`);
  }

  return (
    <form onSubmit={submit} role="search" className="relative w-full sm:w-80">
      <label htmlFor="admin-order-search" className="sr-only">
        Search orders
      </label>
      <Search
        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
        aria-hidden="true"
      />
      <input
        id="admin-order-search"
        type="search"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder="Order number, name, phone, pincode"
        className="h-10 w-full rounded-lg border border-gray-300 bg-white pl-9 pr-9 text-sm
          focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
      />
      {value && (
        <button
          type="button"
          onClick={clear}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-gray-400 hover:text-gray-600"
        >
          <X className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only">Clear search</span>
        </button>
      )}
    </form>
  );
}
