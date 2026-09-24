/**
 * Catalog reads. Called from server components, so results go through Next's
 * data cache with a short revalidate window and a tag the admin console can
 * bust after a price or stock edit.
 */

import { apiFetch, apiFetchOrNull } from "./client";
import type {
  Category,
  ProductDetail,
  ProductListResponse,
  ProductSort,
  ProductSummary,
} from "./types";

export const CATALOG_TAG = "catalog";

/** Not `as const`: `tags` must stay a mutable string[] for Next's fetch options. */
const CATALOG_CACHE = { revalidate: 60, tags: [CATALOG_TAG] };

export function getCategories(): Promise<Category[]> {
  return apiFetch<Category[]>("/categories", { ...CATALOG_CACHE });
}

export interface ProductQuery {
  q?: string;
  category?: string;
  featured?: boolean;
  inStockOnly?: boolean;
  minPricePaise?: number;
  maxPricePaise?: number;
  sort?: ProductSort;
  page?: number;
  pageSize?: number;
}

export function getProducts(query: ProductQuery = {}): Promise<ProductListResponse> {
  return apiFetch<ProductListResponse>("/products", {
    ...CATALOG_CACHE,
    query: {
      q: query.q,
      category: query.category,
      featured: query.featured,
      in_stock_only: query.inStockOnly,
      min_price_paise: query.minPricePaise,
      max_price_paise: query.maxPricePaise,
      sort: query.sort,
      page: query.page,
      page_size: query.pageSize,
    },
  });
}

export function getFeaturedProducts(limit = 8): Promise<ProductSummary[]> {
  return apiFetch<ProductSummary[]>("/products/featured", {
    ...CATALOG_CACHE,
    query: { limit },
  });
}

/** Returns null when the product does not exist, so pages can call notFound(). */
export function getProduct(slug: string): Promise<ProductDetail | null> {
  return apiFetchOrNull<ProductDetail>(`/products/${encodeURIComponent(slug)}`, {
    ...CATALOG_CACHE,
  });
}
