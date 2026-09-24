import { cn } from "@/lib/utils";
import { discountPercent, formatPaise } from "@/lib/utils";

export interface PriceProps {
  pricePaise: number;
  mrpPaise?: number | null;
  /** Shown as "Rs 45 - Rs 99" when a product has several pack sizes. */
  maxPricePaise?: number | null;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const SIZES = {
  sm: { price: "text-sm font-semibold", mrp: "text-xs", save: "text-xs" },
  md: { price: "text-base font-semibold", mrp: "text-sm", save: "text-xs" },
  lg: { price: "text-2xl font-bold", mrp: "text-base", save: "text-sm" },
} as const;

/**
 * Price with an optional struck-through MRP and the saving.
 *
 * The MRP is marked up with `<s>` and given a screen-reader label, so it is not
 * read out as the price the customer will pay.
 */
export function Price({
  pricePaise,
  mrpPaise,
  maxPricePaise,
  size = "md",
  className,
}: PriceProps) {
  const styles = SIZES[size];
  const saving = discountPercent(pricePaise, mrpPaise);
  const isRange = maxPricePaise != null && maxPricePaise > pricePaise;

  return (
    <div className={cn("flex flex-wrap items-baseline gap-x-2 gap-y-1", className)}>
      <span className={cn("text-gray-900", styles.price)}>
        {formatPaise(pricePaise)}
        {isRange && (
          <>
            <span className="mx-1 font-normal text-gray-400">–</span>
            {formatPaise(maxPricePaise)}
          </>
        )}
      </span>

      {saving !== null && !isRange && (
        <>
          <s className={cn("text-gray-400", styles.mrp)}>
            <span className="sr-only">Maximum retail price </span>
            {formatPaise(mrpPaise!)}
          </s>
          <span className={cn("font-medium text-brand-700", styles.save)}>{saving}% off</span>
        </>
      )}
    </div>
  );
}
