import Image from "next/image";

import { cn } from "@/lib/utils";

export interface ProductImageProps {
  src?: string | null;
  alt: string;
  sizes?: string;
  priority?: boolean;
  className?: string;
}

/**
 * Product photo with a branded fallback.
 *
 * Seeded products point at local SVG placeholders; real photos uploaded from the
 * admin console are served from Cloudinary. When there is no image at all we
 * draw a simple tile rather than leaving a broken frame.
 */
export function ProductImage({
  src,
  alt,
  sizes = "(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 25vw",
  priority = false,
  className,
}: ProductImageProps) {
  if (!src) {
    return (
      <div
        className={cn(
          "flex items-center justify-center bg-gradient-to-br from-brand-50 to-brand-100",
          className,
        )}
        role="img"
        aria-label={`${alt} (no photo available)`}
      >
        <span className="text-3xl font-semibold text-brand-300" aria-hidden="true">
          {alt.charAt(0).toUpperCase()}
        </span>
      </div>
    );
  }

  return (
    <Image
      src={src}
      alt={alt}
      fill
      sizes={sizes}
      priority={priority}
      className={cn("object-cover", className)}
    />
  );
}
