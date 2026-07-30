import { Injectable, NotFoundException } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';

export interface ActivePrice {
  productId: string;
  pricePerUnit: number; // paise per selling unit (per kg or per piece)
  mrp: number;
}

/**
 * Owns per-zone pricing. A product can be priced differently per zone/dark
 * store; we resolve the currently-effective PriceRule. (Promotions/coupons and
 * surge are future extensions layered on top of this resolver.)
 */
@Injectable()
export class PricingService {
  constructor(private readonly prisma: PrismaService) {}

  async getActivePrice(
    productId: string,
    zoneId: string,
    at: Date = new Date(),
  ): Promise<ActivePrice> {
    const rule = await this.prisma.priceRule.findFirst({
      where: {
        productId,
        zoneId,
        effectiveFrom: { lte: at },
        OR: [{ effectiveTo: null }, { effectiveTo: { gte: at } }],
      },
      orderBy: { effectiveFrom: 'desc' },
    });
    if (!rule) {
      throw new NotFoundException(
        `No active price for product ${productId} in zone ${zoneId}`,
      );
    }
    return {
      productId,
      pricePerUnit: rule.pricePerUnit,
      mrp: rule.mrp,
    };
  }

  /** Bulk resolver for building a storefront (one query, indexed by productId). */
  async getActivePricesForZone(
    zoneId: string,
    at: Date = new Date(),
  ): Promise<Map<string, ActivePrice>> {
    const rules = await this.prisma.priceRule.findMany({
      where: {
        zoneId,
        effectiveFrom: { lte: at },
        OR: [{ effectiveTo: null }, { effectiveTo: { gte: at } }],
      },
      orderBy: { effectiveFrom: 'desc' },
    });
    const map = new Map<string, ActivePrice>();
    for (const r of rules) {
      // first (most recent) wins because of the desc ordering
      if (!map.has(r.productId)) {
        map.set(r.productId, {
          productId: r.productId,
          pricePerUnit: r.pricePerUnit,
          mrp: r.mrp,
        });
      }
    }
    return map;
  }
}
