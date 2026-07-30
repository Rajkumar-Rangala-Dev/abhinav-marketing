# FreshVeg Backend (Phase 0–1 MVP)

A runnable implementation of the [platform architecture](../docs/02-system-architecture.md) as a **NestJS + TypeScript modular monolith**. Each module maps 1:1 to a future microservice, and the in-process event bus is the seam along which they will later split. It implements the make-or-break fresh-veg flows end to end:

- **Serviceability geofence** — is a location inside the ~20 km Visakhapatnam zone? (point-in-polygon)
- **Variable-weight pricing & reconciliation** — estimate → pre-auth (+buffer) → pack actual weight → capture + auto-refund the difference
- **FEFO inventory** — reserve stock from the earliest-expiring batch first, atomically
- **Order saga + state machine** — a distributed-transaction-style lifecycle with compensating rollbacks
- **Greedy rider dispatch**, OTP delivery, and **event-driven notifications**

> **Why a monolith?** See [docs/07 — Roadmap](../docs/07-roadmap-and-phases.md): "Phase 0–1 ships thin; add microservice granularity when data demands." The bounded contexts and event bus are already in place, so extraction into services is mechanical, not a rewrite.

## Tech

| Concern | This MVP | Production target (see [docs/03](../docs/03-tech-stack.md)) |
|---------|----------|-------------------------------------------------------------|
| Framework | NestJS (TypeScript) | Same |
| Persistence | Prisma + **SQLite** (zero infra) | Prisma + **PostgreSQL** |
| Geo | point-in-polygon in app code | **PostGIS** (`ST_Contains`) |
| Events | in-process `EventBus` | **Kafka** |
| Payments | mock gateway (pre-auth/capture/refund) | **Razorpay** adapter |
| Search | DB query | **Elasticsearch** |

The seams (repository via Prisma, `EventBus`, `PaymentsService`) are designed so each swap is an adapter change, not a caller change.

## Prerequisites

- Node.js 20+ (built & tested on Node 22)

## Setup & Run

```bash
cd backend
npm install
cp .env.example .env          # SQLite + PREAUTH_BUFFER_PCT=0.15
npx prisma generate           # generate the Prisma client
npx prisma db push            # create the SQLite schema (dev.db)
npm run seed                  # seed Visakhapatnam zone, stores, catalog, stock
npm run start:prod            # or: npm run start:dev
```

Server listens on `http://localhost:3000`. Health check: `GET /health`.

## Run the end-to-end demo

With the server running and the DB seeded, in another shell:

```bash
bash scripts/demo.sh
```

It walks the full lifecycle and prints each step: serviceability (in/out of zone) → storefront → cart → checkout (pre-auth + FEFO reservation) → pick → **pack with actual weights (reconcile + capture + refund)** → assign rider → dispatch → deliver, ending with the final bill and the complete event trail.

Example final output:

```
status      : DELIVERED
estimated   : Rs 144.0      # 2kg tomato + 1kg onion + Rs29 delivery
final       : Rs 141.7      # billed to actual packed weight (1960g + 980g)
captured    : Rs 141.7
refunds     : [23.9]        # unused pre-auth hold auto-refunded
```

## Tests

```bash
npm test
```

Unit tests cover the pure, high-risk domain logic:
`money.util` (per-kg pricing/rounding), `geo.util` (geofence + distance), `fefo` (expiry-ordered allocation), `reconciliation` (final billing math), and the `order-state.machine` (legal transitions only).

## HTTP API

Auth is an MVP stand-in: pass the customer id in the `x-user-id` header (real OTP/JWT is the production Identity service). The seed prints IDs and also writes `prisma/.seed-ids.json`.

| Method & path | Purpose |
|---------------|---------|
| `GET /health` | liveness |
| `GET /me` | current user + addresses |
| `GET /zones` | active zones + dark stores |
| `GET /serviceability/check?lat=&lng=` | 20 km geofence gate |
| `GET /zones/:zoneId/storefront` | catalog + prices for a zone |
| `POST /cart/items` | add/update a cart item (variable-weight estimate) |
| `GET /cart/:cartId` | view cart |
| `DELETE /cart/:cartId/items/:productId` | remove item |
| `POST /orders/checkout` | place order (pre-auth + FEFO reserve saga) |
| `GET /orders/:orderId` | order detail + event trail |
| `POST /orders/:orderId/cancel` | cancel (releases stock, voids auth) |
| `POST /fulfillment/orders/:orderId/start-picking` | picker begins |
| `POST /fulfillment/orders/:orderId/pack` | submit actual weights → reconcile |
| `POST /delivery/orders/:orderId/assign` | assign nearest rider |
| `POST /delivery/orders/:orderId/dispatch` | out for delivery |
| `POST /delivery/orders/:orderId/deliver` | complete with OTP |

## Module → future service map

```
src/modules/
  identity/       -> Identity & Auth service
  catalog/        -> Catalog & Search service
  pricing/        -> Pricing & Promotions service
  serviceability/ -> Logistics & Geo service (geofence, store selection)
  inventory/      -> Inventory & Stock service (FEFO)
  cart/           -> Cart & Checkout service
  orders/         -> Order Management service (saga + reconciliation)
  fulfillment/    -> Fulfillment (Picking) service
  payments/       -> Payments & Wallet service
  delivery/       -> Delivery / Dispatch service
  notifications/  -> Notification service
src/common/       -> shared infra: prisma, event bus, money & geo utils
```

## Conventions

- **Money** is stored in **paise** (integers) everywhere — never floats.
- **Quantities** are **base units**: grams for `KG` products, count for `PIECE`.
- **"Enums"** are strings (SQLite has no native enum); allowed values live in `src/common/enums.ts`.
- Every order write goes through the **state machine** (`assertTransition`) and records an **`OrderEvent`** + publishes a domain event.

## Not in this MVP (by design)

Real auth, GraphQL BFF, Elasticsearch, Kafka, PostGIS, delivery slots UI, substitutions UX, promotions/coupons, ML forecasting, and the iOS/Android/Web clients. These are later phases in [docs/07](../docs/07-roadmap-and-phases.md). The domain seams above are already in place for them.
