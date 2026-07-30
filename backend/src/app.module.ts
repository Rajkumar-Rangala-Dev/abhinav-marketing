import { Module } from '@nestjs/common';
import { AppController } from './app.controller';
import { PrismaModule } from './common/prisma/prisma.module';
import { EventsModule } from './common/events/events.module';
import { IdentityModule } from './modules/identity/identity.module';
import { CatalogModule } from './modules/catalog/catalog.module';
import { PricingModule } from './modules/pricing/pricing.module';
import { ServiceabilityModule } from './modules/serviceability/serviceability.module';
import { InventoryModule } from './modules/inventory/inventory.module';
import { CartModule } from './modules/cart/cart.module';
import { OrdersModule } from './modules/orders/orders.module';
import { PaymentsModule } from './modules/payments/payments.module';
import { FulfillmentModule } from './modules/fulfillment/fulfillment.module';
import { DeliveryModule } from './modules/delivery/delivery.module';
import { NotificationsModule } from './modules/notifications/notifications.module';

/**
 * Modular monolith. Each feature module maps 1:1 to a future microservice
 * (docs/02). PrismaModule + EventsModule are @Global infrastructure; the event
 * bus is the seam along which modules will later split into services.
 */
@Module({
  imports: [
    PrismaModule,
    EventsModule,
    IdentityModule,
    CatalogModule,
    PricingModule,
    ServiceabilityModule,
    InventoryModule,
    CartModule,
    OrdersModule,
    PaymentsModule,
    FulfillmentModule,
    DeliveryModule,
    NotificationsModule,
  ],
  controllers: [AppController],
})
export class AppModule {}
