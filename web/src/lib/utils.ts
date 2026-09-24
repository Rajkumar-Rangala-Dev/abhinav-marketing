import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge Tailwind class names, with later classes winning conflicts. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/**
 * Format integer paise as an Indian-grouped rupee string.
 * 4500 -> "₹45", 123456789 -> "₹12,34,567.89"
 *
 * Whole rupee amounts drop the decimals, which is how prices are written on a
 * shop board. Pass `alwaysShowPaise` when aligning a column of figures.
 */
export function formatPaise(paise: number, options: { alwaysShowPaise?: boolean } = {}): string {
  const negative = paise < 0;
  const abs = Math.abs(paise);
  const rupees = Math.floor(abs / 100);
  const remainder = abs % 100;
  const showPaise = options.alwaysShowPaise || remainder !== 0;

  const grouped = new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: showPaise ? 2 : 0,
    maximumFractionDigits: showPaise ? 2 : 0,
  }).format(showPaise ? abs / 100 : rupees);

  return `${negative ? "-" : ""}\u20b9${grouped}`;
}

/** "200 g", "1 litre", "2 pieces" - the unit string shown next to a variant. */
export function formatUnit(unit: string, value: number): string {
  const rounded = Number.isInteger(value) ? value : Number(value.toFixed(3));
  switch (unit) {
    case "g":
      return `${rounded} g`;
    case "kg":
      return `${rounded} kg`;
    case "ml":
      return `${rounded} ml`;
    case "l":
      return rounded === 1 ? "1 litre" : `${rounded} litres`;
    case "piece":
      return rounded === 1 ? "1 piece" : `${rounded} pieces`;
    case "packet":
      return rounded === 1 ? "1 pack" : `${rounded} packs`;
    case "dozen":
      return rounded === 1 ? "1 dozen" : `${rounded} dozen`;
    case "bundle":
      return rounded === 1 ? "1 bundle" : `${rounded} bundles`;
    default:
      return `${rounded} ${unit}`;
  }
}

/** "4.2 km away" / "800 m away" */
export function formatDistance(km: number): string {
  if (km < 1) return `${Math.round(km * 1000)} m away`;
  return `${km.toFixed(1)} km away`;
}

/** Percentage saved, or null when there is nothing to show. */
export function discountPercent(pricePaise: number, mrpPaise?: number | null): number | null {
  if (!mrpPaise || mrpPaise <= pricePaise) return null;
  return Math.round(((mrpPaise - pricePaise) / mrpPaise) * 100);
}

/** Sleep helper used by retry/polling code. */
export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
