import { Injectable } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { PricingService } from '../pricing/pricing.service';

export interface StorefrontProduct {
  id: string;
  name: string;
  description: string;
  unitType: string;
  isVariableWeight: boolean;
  stepQty: number;
  grade: string;
  shelfLifeDays: number;
  imageUrl: string;
  categoryId: string;
  pricePerUnit: number | null; // paise; null if unpriced in this zone
  mrp: number | null;
}

export interface Storefront {
  zoneId: string;
  categories: { id: string; name: string; sortOrder: number }[];
  products: StorefrontProduct[];
}

/**
 * Read model for the customer storefront: the products listed & priced for a
 * given zone. In production this is denormalized into Elasticsearch for search;
 * the shape returned here is what that index would serve.
 */
@Injectable()
export class CatalogService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly pricing: PricingService,
  ) {}

  async getStorefront(zoneId: string): Promise<Storefront> {
    const [categories, listings, priceMap] = await Promise.all([
      this.prisma.category.findMany({ orderBy: { sortOrder: 'asc' } }),
      this.prisma.zoneProduct.findMany({
        where: { zoneId, isListed: true },
        include: { product: true },
      }),
      this.pricing.getActivePricesForZone(zoneId),
    ]);

    const products: StorefrontProduct[] = listings.map((l) => {
      const price = priceMap.get(l.productId);
      return {
        id: l.product.id,
        name: l.product.name,
        description: l.product.description,
        unitType: l.product.unitType,
        isVariableWeight: l.product.isVariableWeight,
        stepQty: l.product.stepQty,
        grade: l.product.grade,
        shelfLifeDays: l.product.shelfLifeDays,
        imageUrl: l.product.imageUrl,
        categoryId: l.product.categoryId,
        pricePerUnit: price?.pricePerUnit ?? null,
        mrp: price?.mrp ?? null,
      };
    });

    return {
      zoneId,
      categories: categories.map((c) => ({
        id: c.id,
        name: c.name,
        sortOrder: c.sortOrder,
      })),
      products,
    };
  }
}
