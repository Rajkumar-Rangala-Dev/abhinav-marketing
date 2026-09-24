/** Test data builders. Every field has a sensible default; override what matters. */

import type { Category, ProductDetail, ProductSummary, ProductVariant } from "@/lib/api/types";

let sequence = 0;
const nextId = () => (sequence += 1);

export function buildVariant(overrides: Partial<ProductVariant> = {}): ProductVariant {
  const price = overrides.price_paise ?? 4500;
  const mrp = overrides.mrp_paise === undefined ? 5500 : overrides.mrp_paise;
  const available = overrides.available_qty ?? 20;

  return {
    id: nextId(),
    label: "200 g",
    sku: `SKU-${nextId()}`,
    unit: "g",
    unit_value: 200,
    price_paise: price,
    mrp_paise: mrp,
    image_url: null,
    stock_status: available > 0 ? "in_stock" : "out_of_stock",
    available_qty: available,
    max_order_qty: 20,
    discount_percent: mrp && mrp > price ? Math.round(((mrp - price) / mrp) * 100) : 0,
    is_available: available > 0,
    ...overrides,
  };
}

export function buildCategory(overrides: Partial<Category> = {}): Category {
  return {
    id: nextId(),
    name: "Mushrooms",
    slug: "mushrooms",
    description: null,
    image_url: null,
    sort_order: 10,
    product_count: 5,
    ...overrides,
  };
}

export function buildProductSummary(overrides: Partial<ProductSummary> = {}): ProductSummary {
  const min = overrides.min_price_paise ?? 4500;
  const max = overrides.max_price_paise ?? 9900;
  const mrp = overrides.min_price_mrp_paise === undefined ? 5500 : overrides.min_price_mrp_paise;

  return {
    id: nextId(),
    name: "Button Mushrooms",
    slug: "button-mushrooms",
    short_description: "Fresh white button mushrooms",
    image_url: null,
    is_featured: false,
    category: { id: 1, name: "Mushrooms", slug: "mushrooms" },
    min_price_paise: min,
    max_price_paise: max,
    min_price_mrp_paise: mrp,
    variant_count: 2,
    stock_status: "in_stock",
    has_price_range: max > min,
    discount_percent: mrp && mrp > min ? Math.round(((mrp - min) / mrp) * 100) : 0,
    ...overrides,
  };
}

export function buildProductDetail(overrides: Partial<ProductDetail> = {}): ProductDetail {
  const variants = overrides.variants ?? [
    buildVariant({ label: "200 g", price_paise: 4500, mrp_paise: 5500 }),
    buildVariant({ label: "500 g", price_paise: 9900, mrp_paise: 12000, unit_value: 500 }),
  ];

  return {
    ...buildProductSummary(overrides),
    description: "Mild flavour, good in curries and pizza.",
    brand: "Abhinav Farms",
    origin: "Local farms, Visakhapatnam district",
    created_at: "2026-09-01T06:00:00Z",
    variants,
    ...overrides,
  };
}
