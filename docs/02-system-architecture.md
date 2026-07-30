# 02 — System Architecture

## Guiding Principles

1. **Microservices, bounded by domain** — each service owns its data and scales independently.
2. **Event-driven core** — services communicate asynchronously via an event bus (Kafka) for resilience and decoupling; synchronous calls only where a request truly needs an immediate answer.
3. **Zone-scoped everything** — catalog, inventory, pricing, and dispatch are all keyed by *zone/dark store*. Adding a zone/city is data + config, never a rewrite.
4. **Stateless services** — state lives in datastores/caches, so services scale horizontally behind load balancers.
5. **API-first** — a single API contract (BFF/GraphQL + REST) serves iOS, Android, and Web identically.
6. **Observability built-in** — logs, metrics, traces, and business dashboards from day one.

## High-Level Topology

```
                 ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
   Customer      │  iOS App     │  │ Android App  │  │  Web (Next)  │
   Rider/Picker  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘
   Admin                │                 │                 │
                        └────────────┬────┴─────────────────┘
                                     ▼
                       ┌───────────────────────────┐
                       │  API Gateway / BFF layer   │  auth, rate-limit,
                       │  (GraphQL + REST, WS/edge) │  routing, aggregation
                       └───────────────┬────────────┘
                                       ▼
        ┌───────────────── Service Mesh (internal APIs + gRPC) ──────────────┐
        │                                                                    │
   ┌────▼─────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────▼────┐
   │ Identity │ │ Catalog  │ │ Cart &   │ │ Order    │ │Inventory │ │ Pricing &  │
   │ & Auth   │ │ & Search │ │ Checkout │ │ Mgmt     │ │ & Stock  │ │ Promotions │
   └──────────┘ └──────────┘ └──────────┘ └────┬─────┘ └──────────┘ └────────────┘
   ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────▼─────┐ ┌──────────┐ ┌────────────┐
   │ Payments │ │Fulfillment│ │ Logistics│ │ Delivery │ │Procurement│ │Notification│
   │ & Wallet │ │(Picking)  │ │ & Geo    │ │ Tracking │ │& Supplier │ │ (push/SMS) │
   └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘ └────────────┘
        │                                                                    │
        └───────────────────────────┬───────────────────────────────────────┘
                                     ▼
                    ┌────────────────────────────────┐
                    │  Kafka Event Bus (backbone)     │
                    └────────────────────────────────┘
                                     │
        ┌────────────────────────────┼────────────────────────────┐
        ▼                            ▼                             ▼
  Postgres+PostGIS            Redis (hot state,          Elasticsearch (catalog
  (per-service DBs)           sessions, geo, locks)      search & suggestions)
                                     │
                                     ▼
                       Analytics / Data Lake (async ETL → warehouse)
```

## Services (Bounded Contexts)

| Service | Responsibility |
|---------|----------------|
| **Identity & Auth** | OTP login, JWT/refresh tokens, roles (customer/picker/rider/admin), addresses, sessions. |
| **Catalog & Search** | SKUs, categories, images, descriptions, per-zone availability; Elasticsearch-backed search, filters, suggestions. |
| **Pricing & Promotions** | Per-kg/unit pricing, zone/slot price rules, coupons, delivery-fee logic, MOV, surge. |
| **Cart & Checkout** | Cart state, price computation, slot selection, order draft, pre-auth amount w/ variable-weight buffer. |
| **Order Management** | Order lifecycle state machine, orchestration (saga), final-weight reconciliation, cancellations/refunds. |
| **Inventory & Stock** | Real-time per-dark-store stock, FEFO batches/lots, reservations, wastage, reorder triggers. |
| **Fulfillment (Picking)** | Picker workflow: pick list, weigh, substitute, pack, handoff. |
| **Logistics & Geo** | Geofencing (serviceability), dark-store selection, ETA, slot capacity, rider allocation/dispatch. |
| **Delivery Tracking** | Live rider GPS, WebSocket streaming to customer, proof-of-delivery. |
| **Payments & Wallet** | Payment gateway integration (UPI/cards/netbanking/COD), pre-auth + capture, refunds, wallet, settlements. |
| **Procurement & Supplier** | Suppliers (farmers/mandis), purchase orders, inbound GRN, quality grading, cost/margin. |
| **Notification** | Push (FCM/APNs), SMS, WhatsApp, email; templated, event-triggered. |
| **Admin/Ops** | Backoffice APIs for all of the above; reporting. |

## Communication Patterns

- **Sync (gRPC/REST):** read paths that need an immediate answer (catalog fetch, price quote, serviceability check, auth).
- **Async (Kafka events):** everything that fans out or can tolerate eventual consistency (`OrderPlaced`, `StockReserved`, `PickingCompleted`, `WeightReconciled`, `RiderAssigned`, `OrderDelivered`, `PaymentCaptured`).
- **Real-time (WebSocket/MQTT):** rider location → customer map; order status pushes.

## Order Lifecycle (State Machine + Saga)

`Order Management` orchestrates a distributed saga so no single failure corrupts an order:

```
CREATED → PAYMENT_PENDING → CONFIRMED → STOCK_RESERVED → PICKING
       → PACKED (weights final) → WEIGHT_RECONCILED (capture/refund delta)
       → OUT_FOR_DELIVERY → DELIVERED  (terminal)
                                    -- any step → CANCELLED / FAILED → compensations
```

Each transition emits an event; compensating actions (release stock, void pre-auth, refund) run automatically on failure. **Idempotency keys** on every write so retries are safe.

## Variable-Weight Flow (the make-or-break detail)

1. Cart estimates price from requested qty (e.g., 1 kg tomato @ ₹40).
2. Checkout **pre-authorizes** estimate + buffer (e.g., +10–15%).
3. Picker weighs actual (0.97 kg) → `Fulfillment` emits `WeightReconciled`.
4. `Order` recomputes final total, `Payments` **captures actual** (or refunds the difference). COD orders update the collectable amount.
5. Customer gets an itemized final bill with actual weights.

## Cross-Cutting Concerns

- **API Gateway:** authn/z, rate limiting, request routing, response aggregation (BFF per client type where useful).
- **Config & Feature Flags:** zone rollout, slot capacity, surge toggles without redeploys.
- **Idempotency & Outbox:** transactional outbox pattern to publish events reliably with DB writes.
- **Security:** TLS everywhere, secrets manager, PCI-scope isolation for payments, least-privilege IAM.
- **Observability:** OpenTelemetry traces, Prometheus/Grafana metrics, centralized logs (ELK/Loki), business KPIs (order funnel, fill rate, wastage, on-time %).

See [04 — Data Model](04-data-model.md) for entities and [05 — Logistics](05-logistics-and-delivery.md) for dispatch/geo details.
