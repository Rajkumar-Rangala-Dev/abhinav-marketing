import {
  BadRequestException,
  Injectable,
  Logger,
  NotFoundException,
} from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { EventBus } from '../../common/events/event-bus';
import { EventType } from '../../common/events/domain-events';
import {
  computePreauthAmount,
  paiseToRupees,
} from '../../common/money/money.util';
import { UnitType } from '../../common/enums';
import { InventoryService, StockRequirement } from '../inventory/inventory.service';
import { PaymentsService } from '../payments/payments.service';
import { ServiceabilityService } from '../serviceability/serviceability.service';
import {
  assertTransition,
  OrderStatus,
} from './order-state.machine';
import { reconcile, ReconcilableItem } from './reconciliation';
import { deliveryFeeFor, OrderPolicy } from './order.config';

export interface CheckoutInput {
  userId: string;
  cartId: string;
  addressId: string;
  paymentMethod: string;
  darkStoreId?: string; // optional override; else nearest serviceable store
}

@Injectable()
export class OrdersService {
  private readonly logger = new Logger(OrdersService.name);
  private readonly bufferPct = Number(process.env.PREAUTH_BUFFER_PCT ?? '0.15');

  constructor(
    private readonly prisma: PrismaService,
    private readonly bus: EventBus,
    private readonly inventory: InventoryService,
    private readonly payments: PaymentsService,
    private readonly serviceability: ServiceabilityService,
  ) {}

  // ───────────────────────── Checkout saga ─────────────────────────

  async checkout(input: CheckoutInput) {
    const cart = await this.prisma.cart.findUnique({
      where: { id: input.cartId },
      include: { items: { include: { product: true } } },
    });
    if (!cart || cart.userId !== input.userId) {
      throw new NotFoundException('Cart not found for user');
    }
    if (cart.status !== 'active') {
      throw new BadRequestException('Cart is not active');
    }
    if (cart.items.length === 0) {
      throw new BadRequestException('Cart is empty');
    }

    const address = await this.prisma.address.findUnique({
      where: { id: input.addressId },
    });
    if (!address || address.userId !== input.userId) {
      throw new NotFoundException('Address not found for user');
    }

    const itemsEstimate = cart.items.reduce(
      (sum, i) => sum + i.estimatedLineTotal,
      0,
    );
    if (itemsEstimate < OrderPolicy.MIN_ORDER_VALUE) {
      throw new BadRequestException(
        `Minimum order value is ${paiseToRupees(OrderPolicy.MIN_ORDER_VALUE)}`,
      );
    }

    // Resolve the fulfilling dark store (must be serviceable + in stock).
    const darkStoreId = await this.resolveDarkStore(
      input.darkStoreId,
      cart.zoneId,
      { lat: address.lat, lng: address.lng },
    );

    const requirements: StockRequirement[] = cart.items.map((i) => ({
      productId: i.productId,
      qty: i.requestedQty,
    }));
    const availability = await this.inventory.checkAvailability(
      darkStoreId,
      requirements,
    );
    if (!availability.fulfillable) {
      throw new BadRequestException(
        'Some items are out of stock at the nearest store',
      );
    }

    const deliveryFee = deliveryFeeFor(itemsEstimate);
    const estimatedTotal = itemsEstimate + deliveryFee;

    // 1) Create order (CREATED) with item snapshots.
    const order = await this.prisma.order.create({
      data: {
        userId: input.userId,
        darkStoreId,
        zoneId: cart.zoneId,
        status: OrderStatus.CREATED,
        estimatedTotal,
        deliveryFee,
        discount: 0,
        paymentMethod: input.paymentMethod,
        addressJson: JSON.stringify(address),
        items: {
          create: cart.items.map((i) => ({
            productId: i.productId,
            requestedQty: i.requestedQty,
            unitPrice: i.estimatedUnitPrice,
            estimatedLineTotal: i.estimatedLineTotal,
          })),
        },
      },
    });
    await this.recordEvent(order.id, EventType.OrderCreated, {
      estimatedTotal,
      darkStoreId,
    });

    try {
      // 2) Pre-authorize payment (estimate + buffer).
      await this.transition(order.id, OrderStatus.PAYMENT_PENDING);
      const preauth = computePreauthAmount(estimatedTotal, this.bufferPct);
      await this.payments.preauthorize(
        order.id,
        input.paymentMethod,
        preauth,
      );
      await this.recordEvent(order.id, EventType.PaymentPreauthorized, {
        preauth,
      });

      // 3) Confirm.
      await this.transition(order.id, OrderStatus.CONFIRMED);
      await this.recordEvent(order.id, EventType.OrderConfirmed, {});

      // 4) Reserve stock (FEFO). Re-checked inside the transaction.
      await this.inventory.reserve(order.id, darkStoreId, requirements);
      await this.transition(order.id, OrderStatus.STOCK_RESERVED);
      await this.recordEvent(order.id, EventType.StockReserved, {});
    } catch (err) {
      // Compensating actions (saga rollback).
      this.logger.error(
        `checkout failed for order ${order.id}: ${(err as Error).message}; compensating`,
      );
      await this.inventory.release(order.id).catch(() => undefined);
      await this.payments.voidAuth(order.id).catch(() => undefined);
      await this.forceCancel(order.id, (err as Error).message);
      throw err;
    }

    // 5) Mark cart ordered; create pick task + delivery shell.
    await this.prisma.cart.update({
      where: { id: cart.id },
      data: { status: 'ordered' },
    });
    await this.prisma.pickTask.create({
      data: { orderId: order.id, darkStoreId, status: 'assigned' },
    });
    await this.prisma.delivery.create({
      data: {
        orderId: order.id,
        status: 'pending',
        otp: String(Math.floor(1000 + Math.random() * 9000)),
      },
    });

    return this.getOrder(order.id);
  }

  private async resolveDarkStore(
    override: string | undefined,
    zoneId: string,
    point: { lat: number; lng: number },
  ): Promise<string> {
    if (override) return override;
    const result = await this.serviceability.check(point);
    if (!result.serviceable || result.zone?.id !== zoneId) {
      throw new BadRequestException('Delivery address is not serviceable');
    }
    if (!result.nearestDarkStore) {
      throw new BadRequestException('No dark store available for this address');
    }
    return result.nearestDarkStore.id;
  }

  // ─────────────────── Fulfillment-driven transitions ───────────────────

  async startPicking(orderId: string) {
    await this.transition(orderId, OrderStatus.PICKING);
    await this.recordEvent(orderId, EventType.PickingStarted, {});
    return this.getOrder(orderId);
  }

  /**
   * Pack the order with ACTUAL weights, reconcile the bill, settle payment.
   * This is the variable-weight heart of the system.
   */
  async packAndReconcile(
    orderId: string,
    packed: { productId: string; packedQty: number }[],
  ) {
    const order = await this.prisma.order.findUnique({
      where: { id: orderId },
      include: { items: { include: { product: true } } },
    });
    if (!order) throw new NotFoundException(`Order ${orderId} not found`);

    const packedMap = new Map(packed.map((p) => [p.productId, p.packedQty]));

    // PICKING -> PACKED
    await this.transition(orderId, OrderStatus.PACKED);
    // persist packed quantities
    for (const item of order.items) {
      const packedQty = packedMap.get(item.productId) ?? item.requestedQty;
      await this.prisma.orderItem.update({
        where: { id: item.id },
        data: { packedQty, status: 'picked' },
      });
    }
    await this.recordEvent(orderId, EventType.OrderPacked, {});

    // Reconcile the final bill from actual weights.
    const reconcilable: ReconcilableItem[] = order.items.map((item) => ({
      productId: item.productId,
      unitType: item.product.unitType as UnitType,
      unitPrice: item.unitPrice,
      requestedQty: item.requestedQty,
      packedQty: packedMap.get(item.productId) ?? item.requestedQty,
    }));
    const result = reconcile(
      reconcilable,
      order.deliveryFee,
      order.discount,
      order.estimatedTotal,
    );

    // Persist per-item finals + order finalTotal.
    for (const r of result.items) {
      await this.prisma.orderItem.updateMany({
        where: { orderId, productId: r.productId },
        data: { finalLineTotal: r.finalLineTotal },
      });
    }
    await this.transition(orderId, OrderStatus.WEIGHT_RECONCILED, {
      finalTotal: result.finalTotal,
    });
    await this.recordEvent(orderId, EventType.WeightReconciled, {
      estimatedTotal: order.estimatedTotal,
      finalTotal: result.finalTotal,
      delta: result.delta,
    });

    // Consume reservations, returning any surplus (packed < reserved) to stock.
    await this.inventory.consume(
      orderId,
      reconcilable.map((r) => ({ productId: r.productId, qty: r.packedQty })),
    );

    // Settle payment: capture the final amount, refund the difference if the
    // pre-auth hold was larger than the final bill.
    await this.payments.capture(orderId, result.finalTotal);
    await this.recordEvent(orderId, EventType.PaymentCaptured, {
      amount: result.finalTotal,
    });
    if (order.paymentMethod !== 'cod') {
      const preauth = computePreauthAmount(
        order.estimatedTotal,
        this.bufferPct,
      );
      const refundDue = Math.max(0, preauth - result.finalTotal);
      if (refundDue > 0) {
        await this.payments.refund(
          orderId,
          refundDue,
          'variable-weight settlement',
        );
        await this.recordEvent(orderId, EventType.PaymentRefunded, {
          amount: refundDue,
        });
      }
    }

    return this.getOrder(orderId);
  }

  // ─────────────────── Delivery-driven transitions ───────────────────

  async markOutForDelivery(orderId: string) {
    await this.transition(orderId, OrderStatus.OUT_FOR_DELIVERY);
    await this.recordEvent(orderId, EventType.OutForDelivery, {});
    return this.getOrder(orderId);
  }

  async markDelivered(orderId: string) {
    await this.transition(orderId, OrderStatus.DELIVERED);
    await this.recordEvent(orderId, EventType.OrderDelivered, {});
    return this.getOrder(orderId);
  }

  // ─────────────────────────── Cancellation ───────────────────────────

  async cancel(orderId: string, reason: string) {
    const order = await this.prisma.order.findUnique({
      where: { id: orderId },
    });
    if (!order) throw new NotFoundException(`Order ${orderId} not found`);
    // Only cancellable before it goes out for delivery.
    assertTransition(order.status as OrderStatus, OrderStatus.CANCELLED);
    await this.inventory.release(orderId).catch(() => undefined);
    await this.payments.voidAuth(orderId).catch(() => undefined);
    await this.forceCancel(orderId, reason);
    return this.getOrder(orderId);
  }

  private async forceCancel(orderId: string, reason: string) {
    await this.prisma.order.update({
      where: { id: orderId },
      data: { status: OrderStatus.CANCELLED },
    });
    await this.recordEvent(orderId, EventType.OrderCancelled, { reason });
  }

  // ─────────────────────────── Helpers ───────────────────────────

  private async transition(
    orderId: string,
    to: OrderStatus,
    extra: Record<string, unknown> = {},
  ) {
    const order = await this.prisma.order.findUnique({
      where: { id: orderId },
    });
    if (!order) throw new NotFoundException(`Order ${orderId} not found`);
    assertTransition(order.status as OrderStatus, to);
    await this.prisma.order.update({
      where: { id: orderId },
      data: { status: to, ...extra },
    });
  }

  private async recordEvent(
    orderId: string,
    type: EventType,
    payload: Record<string, unknown>,
  ) {
    await this.prisma.orderEvent.create({
      data: { orderId, type, payloadJson: JSON.stringify(payload) },
    });
    await this.bus.publish({
      type,
      orderId,
      payload,
      occurredAt: new Date(),
    });
  }

  async getOrder(orderId: string) {
    const order = await this.prisma.order.findUnique({
      where: { id: orderId },
      include: {
        items: { include: { product: true } },
        payment: { include: { refunds: true } },
        delivery: { include: { rider: true } },
        events: { orderBy: { occurredAt: 'asc' } },
      },
    });
    if (!order) throw new NotFoundException(`Order ${orderId} not found`);
    return order;
  }
}
