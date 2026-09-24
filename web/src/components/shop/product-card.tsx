import Link from "next/link";

import { Tilt } from "@/components/motion/tilt";
import { Badge } from "@/components/ui/badge";
import type { ProductSummary } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { Price } from "./price";
import { ProductImage } from "./product-image";
import { StockBadge } from "./stock-badge";

export interface ProductCardProps {
  product: ProductSummary;
  priority?: boolean;
}

/**
 * Product tile for grids.
 *
 * The whole card is one link, so there is a single tab stop and a generous tap
 * target on a phone. Pack-size choice happens on the product page, because a
 * product here may have several prices.
 *
 * `Tilt` leans the card toward the pointer and shifts the photo against that
 * lean, which gives the grid some depth on a desktop. It collapses to a plain
 * wrapper on touchscreens and for reduced-motion visitors.
 */
export function ProductCard({ product, priority = false }: ProductCardProps) {
  const soldOut = product.stock_status === "out_of_stock";

  return (
    <Tilt className="h-full w-full">
      <Link
        href={`/products/${product.slug}`}
        className={cn(
          "group flex h-full flex-col overflow-hidden rounded-xl border border-gray-200 bg-white",
          "shadow-card transition-shadow duration-300 hover:shadow-card-hover",
        )}
      >
        <div className="relative aspect-square overflow-hidden bg-gray-50">
          {/* Pre-scaled so the depth shift never exposes an edge. */}
          <ProductImage
            src={product.image_url}
            alt={product.name}
            priority={priority}
            className="am-tilt-depth scale-105 transition-transform duration-500 group-hover:scale-110"
          />

          {product.discount_percent > 0 && !soldOut && (
            <span className="absolute left-2 top-2 rounded-md bg-brand-600 px-2 py-1 text-xs font-semibold text-white">
              {product.discount_percent}% off
            </span>
          )}

          {soldOut && (
            <div className="absolute inset-0 flex items-center justify-center bg-white/70">
              <Badge tone="danger">Sold out</Badge>
            </div>
          )}
        </div>

        <div className="flex flex-1 flex-col gap-1.5 p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-brand-700">
            {product.category.name}
          </p>

          <h3 className="line-clamp-2 text-sm font-medium text-gray-900 group-hover:text-brand-700">
            {product.name}
          </h3>

          {product.short_description && (
            <p className="line-clamp-2 text-xs text-gray-500">{product.short_description}</p>
          )}

          <div className="mt-auto pt-2">
            <Price
              pricePaise={product.min_price_paise}
              mrpPaise={product.min_price_mrp_paise}
              maxPricePaise={product.has_price_range ? product.max_price_paise : null}
            />

            <div className="mt-1.5 flex items-center justify-between gap-2">
              <span className="text-xs text-gray-500">
                {product.variant_count === 1
                  ? "1 pack size"
                  : `${product.variant_count} pack sizes`}
              </span>
              {!soldOut && <StockBadge status={product.stock_status} hideWhenInStock />}
            </div>
          </div>
        </div>
      </Link>
    </Tilt>
  );
}
