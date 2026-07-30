import { Injectable, NotFoundException } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { OrdersService } from '../orders/orders.service';

/**
 * Picker workflow at the dark store. Delegates order-state changes and the
 * money-critical reconciliation to OrdersService (single source of truth for
 * the order aggregate). This service owns the PickTask lifecycle only.
 */
@Injectable()
export class FulfillmentService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly orders: OrdersService,
  ) {}

  /** Picker starts pulling items from shelves (FEFO pick list). */
  async startPicking(orderId: string, pickerId?: string) {
    const task = await this.prisma.pickTask.findUnique({ where: { orderId } });
    if (!task) throw new NotFoundException(`No pick task for order ${orderId}`);
    await this.prisma.pickTask.update({
      where: { orderId },
      data: { status: 'picking', pickerId, startedAt: new Date() },
    });
    return this.orders.startPicking(orderId);
  }

  /**
   * Picker weighs & packs each item, submitting ACTUAL quantities. This triggers
   * the variable-weight reconciliation and payment settlement.
   */
  async pack(
    orderId: string,
    lines: { productId: string; packedQty: number }[],
  ) {
    const task = await this.prisma.pickTask.findUnique({ where: { orderId } });
    if (!task) throw new NotFoundException(`No pick task for order ${orderId}`);
    await this.prisma.pickTask.update({
      where: { orderId },
      data: { status: 'packed', completedAt: new Date() },
    });
    return this.orders.packAndReconcile(orderId, lines);
  }
}
