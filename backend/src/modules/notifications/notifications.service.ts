import { Injectable, Logger, OnModuleInit } from '@nestjs/common';
import { EventBus } from '../../common/events/event-bus';
import { EventType } from '../../common/events/domain-events';

/**
 * Notification service. In production this fans out to FCM/APNs/SMS/WhatsApp.
 * Here it subscribes to domain events and logs the customer-facing message that
 * would be sent — demonstrating the event-driven, decoupled design (Order never
 * calls Notification directly).
 */
@Injectable()
export class NotificationsService implements OnModuleInit {
  private readonly logger = new Logger(NotificationsService.name);

  constructor(private readonly bus: EventBus) {}

  onModuleInit(): void {
    const notify = (message: string) => (e: { orderId?: string }) =>
      this.logger.log(`[notify] order ${e.orderId}: ${message}`);

    this.bus.subscribe(EventType.OrderConfirmed, notify('Order confirmed 🧺'));
    this.bus.subscribe(
      EventType.OrderPacked,
      notify('Your veggies are packed & weighed'),
    );
    this.bus.subscribe(
      EventType.WeightReconciled,
      notify('Final bill ready (charged to actual weight)'),
    );
    this.bus.subscribe(
      EventType.OutForDelivery,
      notify('Rider is on the way 🛵'),
    );
    this.bus.subscribe(EventType.OrderDelivered, notify('Delivered — enjoy! 🥬'));
    this.bus.subscribe(
      EventType.OrderCancelled,
      notify('Order cancelled & refund initiated'),
    );
  }
}
