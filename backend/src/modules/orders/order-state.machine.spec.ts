import {
  assertTransition,
  canTransition,
  isTerminal,
  OrderStatus,
} from './order-state.machine';

describe('order state machine', () => {
  it('allows the full happy-path sequence', () => {
    const path: OrderStatus[] = [
      OrderStatus.CREATED,
      OrderStatus.PAYMENT_PENDING,
      OrderStatus.CONFIRMED,
      OrderStatus.STOCK_RESERVED,
      OrderStatus.PICKING,
      OrderStatus.PACKED,
      OrderStatus.WEIGHT_RECONCILED,
      OrderStatus.OUT_FOR_DELIVERY,
      OrderStatus.DELIVERED,
    ];
    for (let i = 0; i < path.length - 1; i++) {
      expect(canTransition(path[i], path[i + 1])).toBe(true);
    }
  });

  it('forbids skipping states', () => {
    expect(canTransition(OrderStatus.CREATED, OrderStatus.STOCK_RESERVED)).toBe(false);
    expect(canTransition(OrderStatus.CONFIRMED, OrderStatus.DELIVERED)).toBe(false);
  });

  it('forbids moving backwards', () => {
    expect(canTransition(OrderStatus.PACKED, OrderStatus.PICKING)).toBe(false);
  });

  it('allows cancellation up to WEIGHT_RECONCILED but not once out for delivery', () => {
    expect(canTransition(OrderStatus.STOCK_RESERVED, OrderStatus.CANCELLED)).toBe(true);
    expect(canTransition(OrderStatus.WEIGHT_RECONCILED, OrderStatus.CANCELLED)).toBe(true);
    expect(canTransition(OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED)).toBe(false);
  });

  it('treats DELIVERED / CANCELLED / FAILED as terminal', () => {
    expect(isTerminal(OrderStatus.DELIVERED)).toBe(true);
    expect(isTerminal(OrderStatus.CANCELLED)).toBe(true);
    expect(isTerminal(OrderStatus.FAILED)).toBe(true);
    expect(isTerminal(OrderStatus.CREATED)).toBe(false);
  });

  it('assertTransition throws on an illegal move', () => {
    expect(() => assertTransition(OrderStatus.CREATED, OrderStatus.DELIVERED)).toThrow(
      /Illegal order transition/,
    );
  });
});
