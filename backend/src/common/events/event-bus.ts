import { Injectable, Logger } from '@nestjs/common';
import { DomainEvent, EventType } from './domain-events';

type Handler = (event: DomainEvent) => void | Promise<void>;

/**
 * In-process pub/sub that mimics the Kafka event backbone. Handlers are invoked
 * asynchronously and their failures are isolated (a failing subscriber never
 * breaks the publisher) — the same guarantee an async broker gives us.
 *
 * To move to Kafka later: implement the same publish()/subscribe() surface over
 * a KafkaJS producer/consumer. Callers do not change.
 */
@Injectable()
export class EventBus {
  private readonly logger = new Logger(EventBus.name);
  private readonly handlers = new Map<EventType, Handler[]>();

  subscribe(type: EventType, handler: Handler): void {
    const list = this.handlers.get(type) ?? [];
    list.push(handler);
    this.handlers.set(type, list);
  }

  async publish(event: DomainEvent): Promise<void> {
    const handlers = this.handlers.get(event.type) ?? [];
    this.logger.debug(
      `event ${event.type}${event.orderId ? ` [order ${event.orderId}]` : ''} -> ${handlers.length} handler(s)`,
    );
    // Fire handlers concurrently; isolate individual failures.
    await Promise.all(
      handlers.map(async (h) => {
        try {
          await h(event);
        } catch (err) {
          this.logger.error(
            `handler for ${event.type} failed: ${(err as Error).message}`,
          );
        }
      }),
    );
  }
}
