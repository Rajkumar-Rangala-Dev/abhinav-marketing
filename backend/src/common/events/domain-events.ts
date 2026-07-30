// Domain event catalog. In production these are Kafka topics/messages
// (see docs/02-system-architecture.md "Communication Patterns"). Here they flow
// through an in-process EventBus so modules never call each other directly.

export const EventType = {
  OrderCreated: 'order.created',
  PaymentPreauthorized: 'payment.preauthorized',
  OrderConfirmed: 'order.confirmed',
  StockReserved: 'stock.reserved',
  StockReleased: 'stock.released',
  PickingStarted: 'fulfillment.picking_started',
  OrderPacked: 'fulfillment.order_packed',
  WeightReconciled: 'order.weight_reconciled',
  PaymentCaptured: 'payment.captured',
  PaymentRefunded: 'payment.refunded',
  RiderAssigned: 'delivery.rider_assigned',
  OutForDelivery: 'delivery.out_for_delivery',
  OrderDelivered: 'order.delivered',
  OrderCancelled: 'order.cancelled',
} as const;
export type EventType = (typeof EventType)[keyof typeof EventType];

export interface DomainEvent<T = Record<string, unknown>> {
  type: EventType;
  orderId?: string;
  payload: T;
  occurredAt: Date;
}
