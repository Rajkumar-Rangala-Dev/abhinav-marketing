/**
 * Order/checkout policy constants (paise). In production these become per-zone
 * DeliveryFeeRule rows (see docs/04); centralised here for the MVP.
 */
export const OrderPolicy = {
  MIN_ORDER_VALUE: 10000, // ₹100 minimum basket (items estimate)
  DELIVERY_FEE: 2900, // ₹29 flat delivery fee
  FREE_DELIVERY_ABOVE: 30000, // free delivery when items estimate >= ₹300
};

export function deliveryFeeFor(itemsEstimate: number): number {
  return itemsEstimate >= OrderPolicy.FREE_DELIVERY_ABOVE
    ? 0
    : OrderPolicy.DELIVERY_FEE;
}
