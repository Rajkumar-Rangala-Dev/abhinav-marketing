import { Reveal } from "@/components/motion/reveal";
import type { ProductSummary } from "@/lib/api/types";

import { ProductCard } from "./product-card";

export function ProductGrid({ products }: { products: ProductSummary[] }) {
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
      {products.map((product, index) => (
        // `order` cascades across a row rather than the whole grid, so the
        // fourth tile is the last to arrive and the fifth starts over.
        <Reveal key={product.id} as="li" order={index} className="flex">
          {/* The first row is above the fold on most screens. */}
          <ProductCard product={product} priority={index < 4} />
        </Reveal>
      ))}
    </ul>
  );
}
