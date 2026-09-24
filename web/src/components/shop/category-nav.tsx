import Link from "next/link";

import type { Category } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export interface CategoryNavProps {
  categories: Category[];
  activeSlug?: string;
  /** Preserve the current search term when switching category. */
  query?: string;
}

/**
 * Horizontal category filter. Scrolls sideways on a phone rather than wrapping
 * into a tall block that pushes products off screen.
 */
export function CategoryNav({ categories, activeSlug, query }: CategoryNavProps) {
  function href(slug?: string): string {
    const params = new URLSearchParams();
    if (slug) params.set("category", slug);
    if (query) params.set("q", query);
    const search = params.toString();
    return search ? `/products?${search}` : "/products";
  }

  return (
    <nav aria-label="Product categories">
      <ul className="flex snap-x gap-2 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        <li className="snap-start">
          <CategoryPill href={href()} active={!activeSlug}>
            All products
          </CategoryPill>
        </li>
        {categories.map((category) => (
          <li key={category.slug} className="snap-start">
            <CategoryPill href={href(category.slug)} active={activeSlug === category.slug}>
              {category.name}
              <span
                className={cn(
                  "ml-1.5 text-xs",
                  activeSlug === category.slug ? "text-white/70" : "text-gray-400",
                )}
              >
                {category.product_count}
              </span>
            </CategoryPill>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function CategoryPill({
  href,
  active,
  children,
}: {
  href: string;
  active: boolean;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "inline-flex h-10 items-center whitespace-nowrap rounded-full border px-4 text-sm font-medium transition-colors",
        active
          ? "border-brand-600 bg-brand-600 text-white"
          : "border-gray-300 bg-white text-gray-700 hover:border-brand-400 hover:text-brand-700",
      )}
    >
      {children}
    </Link>
  );
}
