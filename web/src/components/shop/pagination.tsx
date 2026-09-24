import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

import type { PageMeta } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export interface PaginationProps {
  meta: PageMeta;
  /** Current query string, without the page parameter. */
  searchParams: Record<string, string | undefined>;
  basePath?: string;
}

/**
 * Page links, rendered as real anchors so they work without JavaScript and can
 * be opened in a new tab.
 */
export function Pagination({ meta, searchParams, basePath = "/products" }: PaginationProps) {
  if (meta.total_pages <= 1) return null;

  function href(page: number): string {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(searchParams)) {
      if (value && key !== "page") params.set(key, value);
    }
    if (page > 1) params.set("page", String(page));
    const search = params.toString();
    return search ? `${basePath}?${search}` : basePath;
  }

  return (
    <nav aria-label="Pagination" className="flex items-center justify-center gap-1">
      {meta.has_previous ? (
        <Link href={href(meta.page - 1)} className={arrowStyles} rel="prev">
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only sm:not-sr-only sm:ml-1">Previous</span>
        </Link>
      ) : (
        <span className={cn(arrowStyles, "cursor-not-allowed opacity-40")} aria-disabled="true">
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only sm:not-sr-only sm:ml-1">Previous</span>
        </span>
      )}

      <ol className="flex items-center gap-1">
        {pageNumbers(meta.page, meta.total_pages).map((page, index) =>
          page === "gap" ? (
            <li key={`gap-${index}`} className="px-2 text-gray-400" aria-hidden="true">
              &hellip;
            </li>
          ) : (
            <li key={page}>
              <Link
                href={href(page)}
                aria-current={page === meta.page ? "page" : undefined}
                aria-label={`Page ${page}`}
                className={cn(
                  "inline-flex h-10 min-w-10 items-center justify-center rounded-lg border px-3 text-sm font-medium",
                  page === meta.page
                    ? "border-brand-600 bg-brand-600 text-white"
                    : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50",
                )}
              >
                {page}
              </Link>
            </li>
          ),
        )}
      </ol>

      {meta.has_next ? (
        <Link href={href(meta.page + 1)} className={arrowStyles} rel="next">
          <span className="sr-only sm:not-sr-only sm:mr-1">Next</span>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      ) : (
        <span className={cn(arrowStyles, "cursor-not-allowed opacity-40")} aria-disabled="true">
          <span className="sr-only sm:not-sr-only sm:mr-1">Next</span>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </span>
      )}
    </nav>
  );
}

const arrowStyles =
  "inline-flex h-10 items-center rounded-lg border border-gray-300 bg-white px-3 text-sm font-medium text-gray-700 hover:bg-gray-50";

/** Window of page numbers around the current page, with gaps at the edges. */
export function pageNumbers(current: number, total: number): (number | "gap")[] {
  if (total <= 7) return Array.from({ length: total }, (_, index) => index + 1);

  const pages: (number | "gap")[] = [1];
  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);

  if (start > 2) pages.push("gap");
  for (let page = start; page <= end; page += 1) pages.push(page);
  if (end < total - 1) pages.push("gap");
  pages.push(total);

  return pages;
}
