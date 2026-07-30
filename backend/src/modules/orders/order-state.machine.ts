/**
 * Order lifecycle state machine (see docs/02 "Order Lifecycle"). Pure and
 * unit-tested. Every write path asks canTransition() before moving an order, so
 * an order can never skip or reverse states, and the saga's compensating paths
 * (-> CANCELLED) are explicit.
 */

export const OrderStatus = {
  CREATED: 'CREATED',
  PAYMENT_PENDING: 'PAYMENT_PENDING',
  CONFIRMED: 'CONFIRMED',
  STOCK_RESERVED: 'STOCK_RESERVED',
  PICKING: 'PICKING',
  PACKED: 'PACKED',
  WEIGHT_RECONCILED: 'WEIGHT_RECONCILED',
  OUT_FOR_DELIVERY: 'OUT_FOR_DELIVERY',
  DELIVERED: 'DELIVERED',
  CANCELLED: 'CANCELLED',
  FAILED: 'FAILED',
} as const;
export type OrderStatus = (typeof OrderStatus)[keyof typeof OrderStatus];

const TRANSITIONS: Record<OrderStatus, OrderStatus[]> = {
  CREATED: ['PAYMENT_PENDING', 'CANCELLED', 'FAILED'],
  PAYMENT_PENDING: ['CONFIRMED', 'CANCELLED', 'FAILED'],
  CONFIRMED: ['STOCK_RESERVED', 'CANCELLED', 'FAILED'],
  STOCK_RESERVED: ['PICKING', 'CANCELLED', 'FAILED'],
  PICKING: ['PACKED', 'CANCELLED', 'FAILED'],
  PACKED: ['WEIGHT_RECONCILED', 'CANCELLED', 'FAILED'],
  WEIGHT_RECONCILED: ['OUT_FOR_DELIVERY', 'CANCELLED', 'FAILED'],
  OUT_FOR_DELIVERY: ['DELIVERED', 'FAILED'],
  DELIVERED: [],
  CANCELLED: [],
  FAILED: [],
};

export function canTransition(from: OrderStatus, to: OrderStatus): boolean {
  return TRANSITIONS[from]?.includes(to) ?? false;
}

export function assertTransition(from: OrderStatus, to: OrderStatus): void {
  if (!canTransition(from, to)) {
    throw new Error(`Illegal order transition: ${from} -> ${to}`);
  }
}

export function isTerminal(status: OrderStatus): boolean {
  return TRANSITIONS[status].length === 0;
}
