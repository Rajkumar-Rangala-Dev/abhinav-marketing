import {
  BadRequestException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { PricingService } from '../pricing/pricing.service';
import { computeLineTotal } from '../../common/money/money.util';
import { UnitType } from '../../common/enums';

export interface CartView {
  id: string;
  userId: string;
  zoneId: string;
  status: string;
  items: {
    productId: string;
    name: string;
    unitType: string;
    requestedQty: number;
    estimatedUnitPrice: number;
    estimatedLineTotal: number;
  }[];
  estimatedItemsTotal: number;
}

@Injectable()
export class CartService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly pricing: PricingService,
  ) {}

  async getOrCreateActiveCart(userId: string, zoneId: string) {
    const existing = await this.prisma.cart.findFirst({
      where: { userId, zoneId, status: 'active' },
    });
    if (existing) return existing;
    return this.prisma.cart.create({ data: { userId, zoneId } });
  }

  async addItem(
    userId: string,
    zoneId: string,
    productId: string,
    requestedQty: number,
  ): Promise<CartView> {
    const product = await this.prisma.product.findUnique({
      where: { id: productId },
    });
    if (!product) throw new NotFoundException(`Product ${productId} not found`);

    // Quantity must be a positive multiple of the sellable step (e.g. 250 g).
    if (requestedQty <= 0 || requestedQty % product.stepQty !== 0) {
      throw new BadRequestException(
        `requestedQty must be a positive multiple of ${product.stepQty} (${
          product.unitType === UnitType.KG ? 'grams' : 'pieces'
        })`,
      );
    }

    const price = await this.pricing.getActivePrice(productId, zoneId);
    const estimatedLineTotal = computeLineTotal(
      product.unitType as UnitType,
      price.pricePerUnit,
      requestedQty,
    );

    const cart = await this.getOrCreateActiveCart(userId, zoneId);
    await this.prisma.cartItem.upsert({
      where: { cartId_productId: { cartId: cart.id, productId } },
      create: {
        cartId: cart.id,
        productId,
        requestedQty,
        estimatedUnitPrice: price.pricePerUnit,
        estimatedLineTotal,
      },
      update: {
        requestedQty,
        estimatedUnitPrice: price.pricePerUnit,
        estimatedLineTotal,
      },
    });

    return this.getCart(cart.id);
  }

  async removeItem(cartId: string, productId: string): Promise<CartView> {
    await this.prisma.cartItem.deleteMany({ where: { cartId, productId } });
    return this.getCart(cartId);
  }

  async getCart(cartId: string): Promise<CartView> {
    const cart = await this.prisma.cart.findUnique({
      where: { id: cartId },
      include: { items: { include: { product: true } } },
    });
    if (!cart) throw new NotFoundException(`Cart ${cartId} not found`);

    const items = cart.items.map((i) => ({
      productId: i.productId,
      name: i.product.name,
      unitType: i.product.unitType,
      requestedQty: i.requestedQty,
      estimatedUnitPrice: i.estimatedUnitPrice,
      estimatedLineTotal: i.estimatedLineTotal,
    }));

    return {
      id: cart.id,
      userId: cart.userId,
      zoneId: cart.zoneId,
      status: cart.status,
      items,
      estimatedItemsTotal: items.reduce(
        (sum, i) => sum + i.estimatedLineTotal,
        0,
      ),
    };
  }
}
