"use client";

import { ZoomIn, ZoomOut } from "lucide-react";
import { useCallback, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { useFinePointer, useReducedMotion } from "@/hooks/use-reduced-motion";
import type { ProductDetail } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { ProductImage } from "./product-image";

const ZOOM = 2.2;

interface GalleryImage {
  src: string;
  label: string;
}

/**
 * Collect the distinct photos for a product: the main shot, plus any pack size
 * that has its own. Duplicates are dropped, because most variants reuse the
 * product photo and thumbnails that all look identical are just noise.
 */
function collectImages(product: ProductDetail): GalleryImage[] {
  const images: GalleryImage[] = [];
  const seen = new Set<string>();

  const push = (src: string | null | undefined, label: string) => {
    if (!src || seen.has(src)) return;
    seen.add(src);
    images.push({ src, label });
  };

  push(product.image_url, product.name);
  for (const variant of product.variants) {
    push(variant.image_url, `${product.name}, ${variant.label}`);
  }

  return images;
}

export interface ProductGalleryProps {
  product: ProductDetail;
}

/**
 * Product photo with zoom, and thumbnails where a product has more than one.
 *
 * The zoom is the point of this component. Buying mushrooms or dairy online
 * comes down to whether it looks fresh, and a 600 px square does not settle
 * that.
 *
 * Two ways in, because one is never enough:
 *  - Hovering with a mouse magnifies around the cursor, which is what people
 *    expect from a shopping site.
 *  - A button pins the zoom on. That is the only route available on a
 *    touchscreen, and the only one a keyboard user has, so it is always
 *    rendered rather than being shown to touch devices alone.
 */
export function ProductGallery({ product }: ProductGalleryProps) {
  const images = collectImages(product);
  const [active, setActive] = useState(0);
  // Transient (mouse is over the image) and sticky (button) zoom are tracked
  // apart, so leaving with the mouse cannot switch off a deliberately pinned zoom.
  const [hoverZoom, setHoverZoom] = useState(false);
  const [pinnedZoom, setPinnedZoom] = useState(false);
  const [origin, setOrigin] = useState("50% 50%");
  const frameRef = useRef<HTMLDivElement>(null);

  const finePointer = useFinePointer();
  const reducedMotion = useReducedMotion();

  const canZoom = images.length > 0;
  const zoomActive = canZoom && (hoverZoom || pinnedZoom);
  const current = images[active];

  const onPointerMove = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (!finePointer || event.pointerType !== "mouse") return;
      const node = frameRef.current;
      if (!node) return;

      const rect = node.getBoundingClientRect();
      const x = ((event.clientX - rect.left) / rect.width) * 100;
      const y = ((event.clientY - rect.top) / rect.height) * 100;
      // Clamp, so the magnified image cannot be pushed past its own edge.
      setOrigin(`${Math.min(100, Math.max(0, x))}% ${Math.min(100, Math.max(0, y))}%`);
    },
    [finePointer],
  );

  return (
    <div>
      <div
        ref={frameRef}
        className={cn(
          "group relative aspect-square overflow-hidden rounded-xl border border-gray-200",
          "bg-gray-50",
          canZoom && finePointer && "cursor-zoom-in",
        )}
        onPointerMove={onPointerMove}
        onPointerEnter={(event) => {
          if (finePointer && event.pointerType === "mouse") setHoverZoom(true);
        }}
        onPointerLeave={() => {
          setHoverZoom(false);
          if (!pinnedZoom) setOrigin("50% 50%");
        }}
      >
        {/* Zoom lives on a wrapper so the next/image underneath keeps its own
         * object-fit and sizing untouched. */}
        <div
          className={cn(
            "absolute inset-0",
            !reducedMotion && "transition-transform duration-300 ease-out",
          )}
          style={{
            transform: zoomActive ? `scale(${ZOOM})` : "scale(1)",
            transformOrigin: origin,
          }}
        >
          {/* Scroll parallax sits on the image itself, so it composes with the
           * zoom transform on the wrapper above rather than fighting it, and is
           * dropped while zoomed so the magnified view holds still. */}
          <ProductImage
            src={current?.src ?? product.image_url}
            alt={current?.label ?? product.name}
            priority
            sizes="(max-width: 1024px) 100vw, 50vw"
            className={zoomActive ? undefined : "am-parallax-media"}
          />
        </div>

        {product.discount_percent > 0 && (
          <span className="pointer-events-none absolute left-3 top-3 rounded-md bg-brand-600 px-2.5 py-1 text-sm font-semibold text-white">
            {product.discount_percent}% off
          </span>
        )}

        {canZoom && (
          <button
            type="button"
            onClick={() => setPinnedZoom((value) => !value)}
            aria-pressed={pinnedZoom}
            className="absolute bottom-3 right-3 inline-flex items-center gap-1.5 rounded-full
              bg-white/95 px-3 py-2 text-xs font-semibold text-gray-800 shadow-card
              transition-colors hover:bg-white
              focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2
              focus-visible:outline-brand-700"
          >
            {pinnedZoom ? (
              <ZoomOut className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ZoomIn className="h-4 w-4" aria-hidden="true" />
            )}
            {pinnedZoom ? "Zoom out" : "Zoom in"}
          </button>
        )}
      </div>

      {images.length > 1 && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {images.map((image, index) => (
            <li key={image.src}>
              <button
                type="button"
                onClick={() => setActive(index)}
                aria-pressed={index === active}
                aria-label={`Show ${image.label}`}
                className={cn(
                  "relative h-16 w-16 overflow-hidden rounded-lg border bg-gray-50",
                  "transition-[transform,border-color] duration-200 hover:-translate-y-0.5",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2",
                  "focus-visible:outline-brand-700",
                  index === active
                    ? "border-brand-600 ring-1 ring-brand-600"
                    : "border-gray-200 hover:border-brand-300",
                )}
              >
                {/* Empty alt: the button's aria-label already names it. */}
                <ProductImage src={image.src} alt="" sizes="64px" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
