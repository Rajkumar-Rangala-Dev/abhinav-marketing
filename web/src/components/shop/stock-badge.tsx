import { Badge } from "@/components/ui/badge";
import type { StockStatus } from "@/lib/api/types";

const LABELS: Record<StockStatus, { text: string; tone: "success" | "accent" | "danger" }> = {
  in_stock: { text: "In stock", tone: "success" },
  low_stock: { text: "Only a few left", tone: "accent" },
  out_of_stock: { text: "Sold out", tone: "danger" },
};

export function StockBadge({
  status,
  hideWhenInStock = false,
}: {
  status: StockStatus;
  /** In-stock is the norm; on cards it is quieter to say nothing. */
  hideWhenInStock?: boolean;
}) {
  if (hideWhenInStock && status === "in_stock") return null;
  const { text, tone } = LABELS[status];
  return <Badge tone={tone}>{text}</Badge>;
}
