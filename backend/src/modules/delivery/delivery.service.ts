import {
  BadRequestException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { OrdersService } from '../orders/orders.service';
import { EventBus } from '../../common/events/event-bus';
import { EventType } from '../../common/events/domain-events';
import { haversineKm } from '../../common/geo/geo.util';
import { DeliveryStatus } from '../../common/enums';

/**
 * Rider dispatch (greedy v1 from docs/05): assign the nearest available rider to
 * the fulfilling dark store. In production the proximity lookup runs on Redis
 * Geo and the assignment evolves into a cost-function optimiser; the surface
 * here (assignNearestRider / markDelivered) stays the same.
 */
@Injectable()
export class DeliveryService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly orders: OrdersService,
    private readonly bus: EventBus,
  ) {}

  async assignNearestRider(orderId: string) {
    const order = await this.prisma.order.findUnique({
      where: { id: orderId },
      include: { darkStore: true, delivery: true },
    });
    if (!order) throw new NotFoundException(`Order ${orderId} not found`);
    if (!order.delivery) {
      throw new BadRequestException('Order has no delivery record');
    }

    const riders = await this.prisma.rider.findMany({
      where: { status: 'available' },
    });
    if (riders.length === 0) {
      throw new BadRequestException('No riders available');
    }

    const storeLoc = { lat: order.darkStore.lat, lng: order.darkStore.lng };
    let best = riders[0];
    let bestKm = haversineKm(storeLoc, { lat: best.lat, lng: best.lng });
    for (const r of riders.slice(1)) {
      const km = haversineKm(storeLoc, { lat: r.lat, lng: r.lng });
      if (km < bestKm) {
        best = r;
        bestKm = km;
      }
    }

    // rough ETA: pickup + ~3 min/km at city speeds
    const etaMinutes = Math.round(5 + bestKm * 3);
    const eta = new Date(Date.now() + etaMinutes * 60_000);

    await this.prisma.$transaction([
      this.prisma.rider.update({
        where: { id: best.id },
        data: { status: 'on_trip' },
      }),
      this.prisma.delivery.update({
        where: { orderId },
        data: { riderId: best.id, status: DeliveryStatus.ASSIGNED, eta },
      }),
    ]);

    await this.bus.publish({
      type: EventType.RiderAssigned,
      orderId,
      payload: { riderId: best.id, distanceKm: bestKm, etaMinutes },
      occurredAt: new Date(),
    });

    return { orderId, riderId: best.id, distanceKm: bestKm, etaMinutes };
  }

  async dispatch(orderId: string) {
    await this.prisma.delivery.update({
      where: { orderId },
      data: { status: DeliveryStatus.OUT_FOR_DELIVERY },
    });
    return this.orders.markOutForDelivery(orderId);
  }

  async markDelivered(orderId: string, otp: string) {
    const delivery = await this.prisma.delivery.findUnique({
      where: { orderId },
    });
    if (!delivery) throw new NotFoundException(`No delivery for ${orderId}`);
    if (delivery.otp !== otp) {
      throw new BadRequestException('Invalid delivery OTP');
    }

    await this.prisma.delivery.update({
      where: { orderId },
      data: { status: DeliveryStatus.DELIVERED, deliveredAt: new Date() },
    });
    if (delivery.riderId) {
      await this.prisma.rider.update({
        where: { id: delivery.riderId },
        data: { status: 'available' },
      });
    }
    return this.orders.markDelivered(orderId);
  }
}
