"use client";

import { Search, X } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

export interface SearchInputProps {
  /** Where results are shown. Submitting navigates here with ?q=... */
  action?: string;
  placeholder?: string;
  autoFocus?: boolean;
}

/**
 * Catalog search box.
 *
 * Typing is debounced and pushed into the URL, so results are shareable and the
 * back button works. Submitting the form navigates immediately, which is what a
 * customer pressing "go" on a phone keyboard expects.
 */
export function SearchInput({
  action = "/products",
  placeholder = "Search mushrooms, milk, paneer...",
  autoFocus = false,
}: SearchInputProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const currentQuery = searchParams.get("q") ?? "";

  const [value, setValue] = useState(currentQuery);
  const isFirstRender = useRef(true);

  // Keep in step when the URL changes from elsewhere, e.g. a category link.
  useEffect(() => {
    setValue(currentQuery);
  }, [currentQuery]);

  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }
    if (value === currentQuery) return;

    const timer = setTimeout(() => {
      router.push(buildUrl(action, searchParams, value));
    }, 350);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    router.push(buildUrl(action, searchParams, value));
  }

  return (
    <form onSubmit={onSubmit} role="search" className="relative w-full">
      <label htmlFor="catalog-search" className="sr-only">
        Search products
      </label>
      <Search
        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
        aria-hidden="true"
      />
      <input
        id="catalog-search"
        type="search"
        name="q"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder={placeholder}
        autoFocus={autoFocus}
        autoComplete="off"
        enterKeyHint="search"
        className="h-11 w-full rounded-lg border border-gray-300 bg-white pl-9 pr-9 text-sm
          text-gray-900 placeholder:text-gray-400 focus:border-brand-500 focus:outline-none
          focus:ring-2 focus:ring-brand-500/30"
      />
      {value && (
        <button
          type="button"
          onClick={() => setValue("")}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-gray-400
            hover:bg-gray-100 hover:text-gray-600"
        >
          <X className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only">Clear search</span>
        </button>
      )}
    </form>
  );
}

/** Preserve other filters, drop the page number, and set (or remove) `q`. */
function buildUrl(action: string, searchParams: URLSearchParams, query: string): string {
  const params = new URLSearchParams(searchParams.toString());
  if (query.trim()) {
    params.set("q", query.trim());
  } else {
    params.delete("q");
  }
  params.delete("page");
  const search = params.toString();
  return search ? `${action}?${search}` : action;
}
