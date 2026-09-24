import { Badge } from "@/components/ui/badge";

type Tone = "brand" | "accent" | "danger" | "neutral" | "success" | "info";

/** Colour by meaning: green is settled, amber needs waiting, red went wrong. */
const TONES: Record<string, Tone> = {
  pending_payment: "accent",
  payment_failed: "danger",
  placed: "info",
  accepted: "brand",
  packed: "brand",
  out_for_delivery: "brand",
  delivered: "success",
  failed_delivery: "accent",
  rejected: "danger",
  cancelled: "neutral",
};

export function OrderStatusBadge({ status, label }: { status: string; label: string }) {
  return <Badge tone={TONES[status] ?? "neutral"}>{label}</Badge>;
}
