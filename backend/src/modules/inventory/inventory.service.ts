import { Injectable, Logger } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { ReservationStatus } from '../../common/enums';
import { allocateFefo, AllocatableBatch } from './fefo';

export interface StockRequirement {
  productId: string;
  qty: number; // base units
}

export interface AvailabilityLine {
  productId: string;
  requiredQty: number;
  availableQty: number;
  sufficient: boolean;
}

@Injectable()
export class InventoryService {
  private readonly logger = new Logger(InventoryService.name);

  constructor(private readonly prisma: PrismaService) {}

  /** Total on-hand (unreserved) quantity for a product at a dark store. */
  async availableQty(productId: string, darkStoreId: string): Promise<number> {
    const agg = await this.prisma.stockBatch.aggregate({
      where: { productId, darkStoreId },
      _sum: { qtyAvailable: true },
    });
    return agg._sum.qtyAvailable ?? 0;
  }

  /** Check a whole basket against one dark store without mutating anything. */
  async checkAvailability(
    darkStoreId: string,
    requirements: StockRequirement[],
  ): Promise<{ fulfillable: boolean; lines: AvailabilityLine[] }> {
    const lines: AvailabilityLine[] = [];
    for (const req of requirements) {
      const availableQty = await this.availableQty(req.productId, darkStoreId);
      lines.push({
        productId: req.productId,
        requiredQty: req.qty,
        availableQty,
        sufficient: availableQty >= req.qty,
      });
    }
    return { fulfillable: lines.every((l) => l.sufficient), lines };
  }

  /**
   * Reserve stock for an order using FEFO, atomically. Decrements batch
   * quantities and records StockReservation rows. Throws if any line cannot be
   * fully satisfied (checkout should have called checkAvailability first, but we
   * re-check inside the transaction to avoid oversell under concurrency).
   */
  async reserve(
    orderId: string,
    darkStoreId: string,
    requirements: StockRequirement[],
  ): Promise<void> {
    await this.prisma.$transaction(async (tx) => {
      for (const req of requirements) {
        const batches = await tx.stockBatch.findMany({
          where: { productId: req.productId, darkStoreId, qtyAvailable: { gt: 0 } },
          orderBy: { expiryDate: 'asc' },
        });
        const allocatable: AllocatableBatch[] = batches.map((b) => ({
          batchId: b.id,
          qtyAvailable: b.qtyAvailable,
          expiryDate: b.expiryDate,
        }));

        const result = allocateFefo(allocatable, req.qty);
        if (!result.fulfilled) {
          throw new Error(
            `Insufficient stock for product ${req.productId} at store ${darkStoreId} (short by ${result.shortBy})`,
          );
        }

        for (const alloc of result.allocations) {
          await tx.stockBatch.update({
            where: { id: alloc.batchId },
            data: { qtyAvailable: { decrement: alloc.qty } },
          });
          await tx.stockReservation.create({
            data: {
              orderId,
              productId: req.productId,
              darkStoreId,
              batchId: alloc.batchId,
              reservedQty: alloc.qty,
              status: ReservationStatus.HELD,
            },
          });
        }
      }
    });
    this.logger.log(`reserved stock for order ${orderId}`);
  }

  /** Compensating action: return held stock to its batches (saga rollback). */
  async release(orderId: string): Promise<void> {
    await this.prisma.$transaction(async (tx) => {
      const held = await tx.stockReservation.findMany({
        where: { orderId, status: ReservationStatus.HELD },
      });
      for (const r of held) {
        await tx.stockBatch.update({
          where: { id: r.batchId },
          data: { qtyAvailable: { increment: r.reservedQty } },
        });
        await tx.stockReservation.update({
          where: { id: r.id },
          data: { status: ReservationStatus.RELEASED },
        });
      }
    });
    this.logger.log(`released stock for order ${orderId}`);
  }

  /**
   * Finalise reservations after packing. For variable-weight items the packed
   * quantity often differs from what was reserved; any positive difference
   * (reserved more than packed) is returned to stock, then reservations are
   * marked consumed.
   */
  async consume(
    orderId: string,
    packed: StockRequirement[],
  ): Promise<void> {
    const packedByProduct = new Map(packed.map((p) => [p.productId, p.qty]));
    await this.prisma.$transaction(async (tx) => {
      const held = await tx.stockReservation.findMany({
        where: { orderId, status: ReservationStatus.HELD },
      });

      // reserved totals per product
      const reservedByProduct = new Map<string, number>();
      for (const r of held) {
        reservedByProduct.set(
          r.productId,
          (reservedByProduct.get(r.productId) ?? 0) + r.reservedQty,
        );
      }

      // return the surplus (reserved - packed) to the earliest reservation's batch
      for (const [productId, reserved] of reservedByProduct) {
        const packedQty = packedByProduct.get(productId) ?? 0;
        let surplus = Math.max(0, reserved - packedQty);
        if (surplus === 0) continue;
        const rows = held.filter((h) => h.productId === productId);
        for (const r of rows) {
          if (surplus <= 0) break;
          const give = Math.min(surplus, r.reservedQty);
          await tx.stockBatch.update({
            where: { id: r.batchId },
            data: { qtyAvailable: { increment: give } },
          });
          surplus -= give;
        }
      }

      await tx.stockReservation.updateMany({
        where: { orderId, status: ReservationStatus.HELD },
        data: { status: ReservationStatus.CONSUMED },
      });
    });
    this.logger.log(`consumed stock for order ${orderId}`);
  }
}
